#!/usr/bin/env python3
"""
Poll Google Sheet for the next actionable task and run one Antigravity CLI session.

Queue (default): TODO, HUMAN_RESPONDED, REJECTED, REVIEW_SCRIPT_DONE, WATTING_PUBLISH
Only rows with Assigne = AI (env TASK_DISPATCHER_ASSIGNEE).
Dispatch precedence (default): … → WATTING_PUBLISH → WATTING_EXPORT (export = copy file, no agent)
Skips dispatch when any task is AI_WORKING or a local lock is held.

Usage:
  .venv-sheets/bin/python scripts/task_dispatcher_antigravity.py --once --dry-run
  .venv-sheets/bin/python scripts/task_dispatcher_antigravity.py --interval 120

Environment:
  GOOGLE_APPLICATION_CREDENTIALS, STORY_SPREADSHEET_ID, STORY_SHEET_TAB
  ANTIGRAVITY_AGENT_BIN (default: agy, antigravity-cli, or antigravity)
  TASK_DISPATCHER_STATUSES (default: see DEFAULT_STATUSES)
  TASK_DISPATCHER_INTERVAL (seconds, default: 120)
  TASK_DISPATCHER_ASSIGNEE (default: AI)
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Run as scripts/task_dispatcher_antigravity.py from repo root
_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from gcp_adc import load_dotenv  # noqa: E402
from sheets_client import (  # noqa: E402
    REPO_ROOT,
    fetch_tasks,
    get_task,
    list_tasks,
    resolve_task_skill,
)

DEFAULT_QUEUE = (
    "HUMAN_RESPONDED",
    "REJECTED",
    "TODO",
    "REVIEW_SCRIPT_DONE",
    "WATTING_PUBLISH",
    "WATTING_EXPORT",
)
DEFAULT_STATUSES = (
    "TODO,HUMAN_RESPONDED,REJECTED,REVIEW_SCRIPT_DONE,WATTING_PUBLISH,WATTING_EXPORT"
)
DEFAULT_ASSIGNEE = "AI"
DISPATCH_TASK_FIELDS = (
    "task_id",
    "task_name",
    "status",
    "priority",
    "skill",
    "sheet_row",
    "assigne",
)

_AUTO_MODEL_NAMES = frozenset({"", "auto", "default"})
LOCK_PATH = REPO_ROOT / "tasks" / ".dispatcher_antigravity.lock"
PROMPT_PATH = REPO_ROOT / "tasks" / ".dispatcher_antigravity_prompt.txt"
LOG_DIR = REPO_ROOT / "logs"
SKILL_PATH = ".cursor/skills/story-sheet-tasks/SKILL.md"

PROMPT_TEMPLATE = """\
Làm sheet task {task_id} (status hiện tại: {status}).

Bắt buộc đọc workflow sheet: {workflow_skill_path}
{child_skill_line}1) .venv-sheets/bin/python scripts/sheets_client.py get {task_id}
2) Nếu status cho phép: start {task_id} → AI_WORKING
3) Thực hiện theo Description; skill pipeline theo cột **Skill** (không suy từ Description)
4) Kết thúc bằng complete hoặc ask — không làm task khác, không commit trừ khi spec yêu cầu

Chỉ làm đúng task {task_id}.\
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_priority(value: str | None) -> tuple[int, str]:
    """Lower sort key = higher priority. Unknown priorities sort last."""
    if not value or not str(value).strip():
        return (9999, "")
    raw = str(value).strip()
    if raw.isdigit():
        return (int(raw), raw)
    m = re.match(r"^P?(\d+)$", raw, re.I)
    if m:
        return (int(m.group(1)), raw)
    lowered = raw.lower()
    named = {"urgent": 0, "high": 1, "medium": 5, "low": 9, "normal": 5}
    if lowered in named:
        return (named[lowered], raw)
    return (5000, raw)


def _normalize_sheet_status(status: str) -> str:
    s = status.strip().upper()
    if s == "HUMAN_RESPONED":
        return "HUMAN_RESPONDED"
    return s


def _status_rank(status: str, order: tuple[str, ...]) -> int:
    s = _normalize_sheet_status(status)
    try:
        return order.index(s)
    except ValueError:
        return len(order)


def resolve_assignee_filter(explicit: str | None) -> str:
    raw = explicit if explicit is not None else os.environ.get(
        "TASK_DISPATCHER_ASSIGNEE", DEFAULT_ASSIGNEE
    )
    return raw.strip().upper()


def task_assigned_to(task: dict[str, Any], assignee: str) -> bool:
    want = assignee.strip().upper()
    if not want:
        return True
    got = (task.get("assigne") or "").strip().upper()
    return got == want


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def read_lock() -> dict[str, Any] | None:
    if not LOCK_PATH.is_file():
        return None
    try:
        data = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(data, dict):
        return None
    pid = int(data.get("pid") or 0)
    if pid == 0:
        return data
    if _pid_alive(pid):
        return data
    try:
        LOCK_PATH.unlink(missing_ok=True)
    except OSError:
        pass
    return None


def write_lock(
    task_id: str,
    *,
    pid: int | None = None,
    mode: str = "inline",
) -> None:
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "pid": pid if pid is not None else os.getpid(),
        "task_id": task_id,
        "started_at": _utc_now(),
        "mode": mode,
    }
    LOCK_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def clear_lock() -> None:
    LOCK_PATH.unlink(missing_ok=True)


def sheet_busy() -> list[dict[str, Any]]:
    return list_tasks(status="AI_WORKING", brief=True)


def pick_next_task(
    statuses: list[str],
    *,
    status_order: tuple[str, ...],
    assignee: str,
) -> dict[str, Any] | None:
    _, tasks = fetch_tasks(
        ",".join(statuses),
        brief=False,
        fields=list(DISPATCH_TASK_FIELDS),
    )
    tasks = [t for t in tasks if task_assigned_to(t, assignee)]
    if not tasks:
        return None

    def sort_key(t: dict[str, Any]) -> tuple[int, int, int]:
        st = _normalize_sheet_status(t.get("status") or "")
        pr = _parse_priority(t.get("priority"))
        row = int(t.get("sheet_row") or 99999)
        return (_status_rank(st, status_order), pr[0], row)

    tasks.sort(key=sort_key)
    return tasks[0]


def build_prompt(task: dict[str, Any]) -> str:
    tid = task["task_id"]
    status = (task.get("status") or "").strip().upper()
    child_path: str | None = None
    try:
        child_path = resolve_task_skill(task)
    except ValueError:
        child_path = None
    if child_path:
        child_skill_line = (
            f"Bắt buộc đọc skill con (cột Skill): {child_path}\n"
        )
    elif (task.get("skill") or "").strip():
        child_skill_line = (
            "Cột Skill có giá trị nhưng không map được — get task, hỏi human hoặc ask.\n"
        )
    else:
        child_skill_line = (
            "Cột Skill trống — sau get: nếu task cần pipeline (video/podcast/ảnh mood/…), "
            "ask human điền Skill hoặc dừng; không đoán skill từ Description.\n"
        )
    return PROMPT_TEMPLATE.format(
        task_id=tid,
        status=status,
        workflow_skill_path=SKILL_PATH,
        child_skill_line=child_skill_line,
    )


def resolve_model(cli: str | None) -> str | None:
    """Return model id for --model, or None to let the CLI pick (Auto)."""
    raw = cli
    if raw is None:
        raw = os.environ.get("TASK_DISPATCHER_MODEL", "").strip()
    else:
        raw = raw.strip()
    if raw.lower() in _AUTO_MODEL_NAMES:
        return None
    return raw


def resolve_agent_bin(explicit: str | None) -> str:
    if explicit:
        return explicit
    env = os.environ.get("ANTIGRAVITY_AGENT_BIN", "").strip()
    if env:
        return env
    found = shutil.which("agy") or shutil.which("antigravity-cli") or shutil.which("antigravity")
    if found:
        return found
    local = Path.home() / ".local/bin" / "agy"
    if local.exists():
        return str(local)
    return "agy"


def build_agent_argv(agent_bin: str, model: str | None, prompt: str) -> list[str]:
    cmd: list[str] = [
        agent_bin,
        "--dangerously-skip-permissions",
        "--print-timeout",
        "40m",
    ]
    if model:
        cmd.extend(["--model", model])
    else:
        logging.debug("agent model: (default / Auto — no --model flag)")
    cmd.extend(["-p", prompt])
    return cmd


def run_agent(
    task: dict[str, Any],
    *,
    agent_bin: str,
    model: str | None,
    dry_run: bool,
) -> int:
    prompt = build_prompt(task)
    argv = build_agent_argv(agent_bin, model, prompt)
    tid = task["task_id"]

    if dry_run:
        model_note = model or "Auto (no --model)"
        logging.info("dry-run agent model: %s", model_note)
        logging.info("dry-run agent command: %s", argv[: -1] + ["<prompt>"])
        logging.info("prompt:\n%s", prompt)
        return 0

    if not shutil.which(agent_bin) and "/" not in agent_bin:
        local = Path(agent_bin)
        if not local.is_file():
            logging.error("Antigravity CLI not found: %r (set ANTIGRAVITY_AGENT_BIN)", agent_bin)
            return 127

    PROMPT_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROMPT_PATH.write_text(prompt, encoding="utf-8")
    logging.info("running antigravity agent for %s (output in this terminal)", tid)
    proc = subprocess.run(argv, cwd=REPO_ROOT)
    return int(proc.returncode)


def _log_task_sheet_status(task_id: str) -> None:
    try:
        row = get_task(task_id)
        logging.info(
            "%s sheet status after agent: %s",
            task_id,
            row.get("status"),
        )
    except (KeyError, OSError, RuntimeError) as exc:
        logging.debug("could not read sheet status for %s: %s", task_id, exc)


def run_tick(
    *,
    statuses: list[str],
    status_order: tuple[str, ...],
    assignee: str,
    agent_bin: str,
    model: str | None,
    dry_run: bool,
) -> tuple[int, bool]:
    """
    Returns (exit_code, completed_dispatch).
    completed_dispatch is True when an agent run finished (lock cleared);
    the main loop uses that to poll the next task immediately without sleeping.
    """
    working = sheet_busy()
    if working:
        logging.info(
            "skip: %d task(s) AI_WORKING (e.g. %s)",
            len(working),
            working[0].get("task_id"),
        )
        return 0, False

    lock = read_lock()
    if lock:
        logging.info(
            "skip: dispatcher lock held pid=%s task=%s",
            lock.get("pid"),
            lock.get("task_id"),
        )
        return 0, False

    task = pick_next_task(
        statuses, status_order=status_order, assignee=assignee
    )
    if not task:
        logging.info(
            "skip: no tasks in queue %s with Assigne=%s",
            statuses,
            assignee,
        )
        return 0, False

    tid = task["task_id"]
    logging.info(
        "dispatch %s status=%s priority=%s row=%s",
        tid,
        task.get("status"),
        task.get("priority"),
        task.get("sheet_row"),
    )

    status = _normalize_sheet_status(task.get("status") or "")

    if dry_run:
        if status == "WATTING_EXPORT":
            from task_export_final import export_final_for_task

            export_final_for_task(tid, dry_run=True)
            logging.info("dry-run export %s (no copy)", tid)
            return 0, False
        code = run_agent(
            task,
            agent_bin=agent_bin,
            model=model,
            dry_run=True,
        )
        return code, False

    write_lock(tid, pid=os.getpid(), mode="inline")
    try:
        if status == "WATTING_EXPORT":
            from task_export_final import export_final_for_task

            logging.info("export Final_file for %s (no antigravity agent)", tid)
            try:
                result = export_final_for_task(tid, dry_run=False)
                logging.info(
                    "exported %s → %s",
                    result.get("source"),
                    result.get("dest"),
                )
                code = 0
            except (KeyError, ValueError, RuntimeError, OSError) as exc:
                logging.error("export failed for %s: %s", tid, exc)
                code = 1
        else:
            code = run_agent(
                task,
                agent_bin=agent_bin,
                model=model,
                dry_run=False,
            )
        _log_task_sheet_status(tid)
        return code, True
    finally:
        clear_lock()


def setup_logging(verbose: bool) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    level = logging.DEBUG if verbose else logging.INFO
    fmt = "%(asctime)s %(levelname)s %(message)s"
    handlers: list[logging.Handler] = [
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_DIR / "task_dispatcher_antigravity.log", encoding="utf-8"),
    ]
    logging.basicConfig(level=level, format=fmt, handlers=handlers)


def parse_statuses(raw: str) -> list[str]:
    parts = [p.strip().upper() for p in re.split(r"[\s,]+", raw) if p.strip()]
    if not parts:
        raise ValueError("empty status list")
    return parts


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Dispatch one sheet task to Antigravity CLI")
    parser.add_argument(
        "--interval",
        type=int,
        default=int(os.environ.get("TASK_DISPATCHER_INTERVAL", "120")),
        help="Seconds to wait when idle (no task / busy); after a task finishes, poll again immediately (default: 120)",
    )
    parser.add_argument(
        "--statuses",
        default=os.environ.get("TASK_DISPATCHER_STATUSES", DEFAULT_STATUSES),
        help=f"Comma-separated queue statuses (default: {DEFAULT_STATUSES})",
    )
    parser.add_argument(
        "--status-order",
        default=None,
        help=(
            "Dispatch precedence within queue (default: "
            "HUMAN_RESPONDED,REJECTED,TODO,REVIEW_SCRIPT_DONE,WATTING_PUBLISH,WATTING_EXPORT)"
        ),
    )
    parser.add_argument(
        "--assignee",
        default=os.environ.get("TASK_DISPATCHER_ASSIGNEE", DEFAULT_ASSIGNEE),
        help=f"Only dispatch rows with Assigne matching this (default: {DEFAULT_ASSIGNEE})",
    )
    parser.add_argument("--agent-bin", default=None, help="Antigravity CLI binary (default: agy/antigravity-cli on PATH)")
    parser.add_argument(
        "--model",
        default=os.environ.get("TASK_DISPATCHER_MODEL"),
        help="Model id for agent, or auto/default to omit --model (Auto). Env: TASK_DISPATCHER_MODEL",
    )
    parser.add_argument("--once", action="store_true", help="Run one poll then exit")
    parser.add_argument("--dry-run", action="store_true", help="Log only; do not spawn agent")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    setup_logging(args.verbose)
    statuses = parse_statuses(args.statuses)
    if args.status_order:
        status_order = tuple(parse_statuses(args.status_order))
    else:
        status_order = DEFAULT_QUEUE
    assignee = resolve_assignee_filter(args.assignee)

    agent_bin = resolve_agent_bin(args.agent_bin)
    model = resolve_model(args.model)

    logging.info(
        "task_dispatcher repo=%s statuses=%s assignee=%s order=%s interval=%ss "
        "model=%s dry_run=%s",
        REPO_ROOT,
        statuses,
        assignee,
        status_order,
        args.interval,
        model or "Auto",
        args.dry_run,
    )

    if args.once:
        code, _ = run_tick(
            statuses=statuses,
            status_order=status_order,
            assignee=assignee,
            agent_bin=agent_bin,
            model=model,
            dry_run=args.dry_run,
        )
        return code

    while True:
        code, completed = run_tick(
            statuses=statuses,
            status_order=status_order,
            assignee=assignee,
            agent_bin=agent_bin,
            model=model,
            dry_run=args.dry_run,
        )
        if code != 0:
            logging.warning("agent exited with code %s", code)
        if completed:
            logging.info("task finished — checking queue for next task")
            continue
        logging.info("idle — sleeping %ss before next poll", args.interval)
        time.sleep(max(1, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
