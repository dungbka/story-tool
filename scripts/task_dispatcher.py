#!/usr/bin/env python3
"""
Poll Google Sheet for the next actionable task and run one Cursor CLI agent session.

Queue (default): TODO, HUMAN_RESPONDED, REVIEW_SCRIPT_DONE
Skips dispatch when any task is AI_WORKING or a local lock is held.

Usage:
  .venv-sheets/bin/python scripts/task_dispatcher.py --once --dry-run
  .venv-sheets/bin/python scripts/task_dispatcher.py --interval 300

Environment:
  GOOGLE_APPLICATION_CREDENTIALS, STORY_SPREADSHEET_ID, STORY_SHEET_TAB
  CURSOR_AGENT_BIN (default: agent)
  TASK_DISPATCHER_STATUSES (default: TODO,HUMAN_RESPONDED,REVIEW_SCRIPT_DONE)
  TASK_DISPATCHER_INTERVAL (seconds, default: 300)
  TASK_DISPATCHER_TERMINAL (macOS: terminal | iterm | inline — default terminal on Darwin)
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

# Run as scripts/task_dispatcher.py from repo root
_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from gcp_adc import load_dotenv  # noqa: E402
from sheets_client import REPO_ROOT, fetch_tasks, list_tasks  # noqa: E402

DEFAULT_QUEUE = ("HUMAN_RESPONDED", "TODO", "REVIEW_SCRIPT_DONE")
DEFAULT_STATUSES = "TODO,HUMAN_RESPONDED,REVIEW_SCRIPT_DONE"
# CLI often rejects `--model auto`; omit --model to use Cursor's default (Auto-like).
_AUTO_MODEL_NAMES = frozenset({"", "auto", "default"})
LOCK_PATH = REPO_ROOT / "tasks" / ".dispatcher.lock"
PROMPT_PATH = REPO_ROOT / "tasks" / ".dispatcher_prompt.txt"
RUN_SCRIPT_PATH = REPO_ROOT / "tasks" / ".dispatcher_run.sh"
LOG_DIR = REPO_ROOT / "logs"
SKILL_PATH = ".cursor/skills/story-sheet-tasks/SKILL.md"

PROMPT_TEMPLATE = """\
Làm sheet task {task_id} (status hiện tại: {status}).

Bắt buộc đọc và tuân thủ: {skill_path}
1) .venv-sheets/bin/python scripts/sheets_client.py get {task_id}
2) Nếu status cho phép: start {task_id} → AI_WORKING
3) Thực hiện theo Description và skill con (kids-youtube-story-video / podcast-tam-su / tiktok-script-writer tùy task)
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


def _status_rank(status: str, order: tuple[str, ...]) -> int:
    s = status.strip().upper()
    try:
        return order.index(s)
    except ValueError:
        return len(order)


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


def wait_for_lock_cleared(*, poll_seconds: float = 3.0) -> int:
    """Wait until dispatch shell removes lock (agent finished or terminal closed)."""
    while True:
        if not LOCK_PATH.is_file():
            return 0
        lock = read_lock()
        if lock is None:
            return 0
        time.sleep(poll_seconds)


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
) -> dict[str, Any] | None:
    _, tasks = fetch_tasks(",".join(statuses), brief=True)
    if not tasks:
        return None

    def sort_key(t: dict[str, Any]) -> tuple[int, int, int]:
        st = (t.get("status") or "").strip().upper()
        pr = _parse_priority(t.get("priority"))
        row = int(t.get("sheet_row") or 99999)
        return (_status_rank(st, status_order), pr[0], row)

    tasks.sort(key=sort_key)
    return tasks[0]


def build_prompt(task: dict[str, Any]) -> str:
    tid = task["task_id"]
    status = (task.get("status") or "").strip().upper()
    return PROMPT_TEMPLATE.format(
        task_id=tid,
        status=status,
        skill_path=SKILL_PATH,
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
    env = os.environ.get("CURSOR_AGENT_BIN", "").strip()
    if env:
        return env
    found = shutil.which("agent") or shutil.which("cursor-agent")
    if found:
        return found
    local = Path.home() / ".local/bin" / "agent"
    if local.exists():
        return str(local)
    return "agent"


def build_agent_argv(agent_bin: str, model: str | None, prompt: str) -> list[str]:
    cmd: list[str] = [
        agent_bin,
        "-p",
        "--force",
        "--workspace",
        str(REPO_ROOT),
        "--approve-mcps",
    ]
    if model:
        cmd.extend(["--model", model])
    else:
        logging.debug("agent model: (default / Auto — no --model flag)")
    cmd.append(prompt)
    return cmd


def _shell_export_path() -> str:
    local_bin = Path.home() / ".local/bin"
    return f'export PATH="{local_bin}:$PATH"'


def write_dispatch_shell_script(
    task: dict[str, Any],
    *,
    agent_bin: str,
    model: str | None,
) -> Path:
    """Bash wrapper: run agent in foreground, stream output, clear lock on exit."""
    prompt = build_prompt(task)
    PROMPT_PATH.write_text(prompt, encoding="utf-8")
    argv = build_agent_argv(agent_bin, model, prompt)
    agent_line = " ".join(shlex.quote(a) for a in argv)

    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        f'REPO_ROOT={shlex.quote(str(REPO_ROOT))}',
        f'LOCK_PATH={shlex.quote(str(LOCK_PATH))}',
        f'TASK_ID={shlex.quote(task["task_id"])}',
        _shell_export_path(),
        'cd "$REPO_ROOT"',
        'if [[ -f "$REPO_ROOT/.env" ]]; then set -a; source "$REPO_ROOT/.env"; set +a; fi',
        'echo "=== Cursor agent — $TASK_ID ==="',
        'echo "Repo: $REPO_ROOT"',
        'echo ""',
        f"{agent_line} &",
        "AGENT_PID=$!",
        (
            '"$REPO_ROOT/.venv-sheets/bin/python" -c "import json, sys; '
            "from pathlib import Path; "
            "p = Path(sys.argv[1]); "
            "d = json.loads(p.read_text(encoding=\\\"utf-8\\\")) if p.is_file() else {}; "
            "d[\\\"pid\\\"] = int(sys.argv[2]); d[\\\"mode\\\"] = \\\"terminal\\\"; "
            'p.write_text(json.dumps(d, indent=2), encoding=\\"utf-8\\")" '
            '"$LOCK_PATH" "$AGENT_PID"'
        ),
        "wait \"$AGENT_PID\"",
        "EXIT_CODE=$?",
        'rm -f "$LOCK_PATH"',
        'echo ""',
        'echo "=== Agent exited with code $EXIT_CODE — $TASK_ID ==="',
        "exit \"$EXIT_CODE\"",
    ]
    RUN_SCRIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RUN_SCRIPT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    RUN_SCRIPT_PATH.chmod(0o755)
    return RUN_SCRIPT_PATH


def _applescript_escape(path: str) -> str:
    return path.replace("\\", "\\\\").replace('"', '\\"')


def open_macos_terminal(script_path: Path, *, terminal: Literal["terminal", "iterm"]) -> None:
    run = f"bash {shlex.quote(str(script_path))}"
    if terminal == "iterm":
        script = f'''
tell application "iTerm"
  activate
  create window with default profile
  tell current session of current window
    write text "{_applescript_escape(run)}"
  end tell
end tell
'''
    else:
        script = f'''
tell application "Terminal"
  activate
  do script "{_applescript_escape(run)}"
end tell
'''
    subprocess.run(
        ["osascript", "-e", script.strip()],
        check=True,
        cwd=REPO_ROOT,
    )


def resolve_terminal_mode(
    *,
    inline_flag: bool,
    terminal_flag: str | None,
) -> Literal["inline", "terminal", "iterm"]:
    if inline_flag:
        return "inline"
    if terminal_flag:
        t = terminal_flag.strip().lower()
        if t in ("inline", "none", "off", "0", "false"):
            return "inline"
        if t == "iterm":
            return "iterm"
        return "terminal"
    env = os.environ.get("TASK_DISPATCHER_TERMINAL", "").strip().lower()
    if env in ("inline", "none", "off"):
        return "inline"
    if env == "iterm":
        return "iterm"
    if platform.system() == "Darwin":
        return "terminal"
    return "inline"


def run_agent(
    task: dict[str, Any],
    *,
    agent_bin: str,
    model: str | None,
    dry_run: bool,
    terminal_mode: Literal["inline", "terminal", "iterm"],
) -> int:
    prompt = build_prompt(task)
    argv = build_agent_argv(agent_bin, model, prompt)

    if dry_run:
        model_note = model or "Auto (no --model)"
        logging.info("dry-run agent model: %s", model_note)
        if terminal_mode != "inline":
            logging.info(
                "dry-run: would open %s with %s",
                terminal_mode,
                RUN_SCRIPT_PATH,
            )
            write_dispatch_shell_script(task, agent_bin=agent_bin, model=model)
            logging.info("dry-run script written to %s", RUN_SCRIPT_PATH)
        else:
            logging.info("dry-run agent command: %s", argv[: -1] + ["<prompt>"])
        logging.info("prompt:\n%s", prompt)
        return 0

    if not shutil.which(agent_bin) and "/" not in agent_bin:
        local = Path(agent_bin)
        if not local.is_file():
            logging.error("Cursor CLI not found: %r (set CURSOR_AGENT_BIN)", agent_bin)
            return 127

    tid = task["task_id"]
    if terminal_mode != "inline":
        if platform.system() != "Darwin":
            logging.warning("terminal mode only on macOS; falling back to inline")
            terminal_mode = "inline"
        else:
            script_path = write_dispatch_shell_script(
                task, agent_bin=agent_bin, model=model
            )
            logging.info(
                "opening %s for %s — watch agent output there",
                terminal_mode,
                tid,
            )
            try:
                open_macos_terminal(script_path, terminal=terminal_mode)
            except subprocess.CalledProcessError as exc:
                logging.error("failed to open terminal: %s", exc)
                return 1
            logging.info("waiting for agent in terminal (lock: %s)", LOCK_PATH)
            wait_for_lock_cleared()
            return 0

    logging.info("spawning agent inline for %s", tid)
    proc = subprocess.run(argv, cwd=REPO_ROOT)
    return int(proc.returncode)


def run_tick(
    *,
    statuses: list[str],
    status_order: tuple[str, ...],
    agent_bin: str,
    model: str | None,
    dry_run: bool,
    terminal_mode: Literal["inline", "terminal", "iterm"],
) -> int:
    working = sheet_busy()
    if working:
        logging.info(
            "skip: %d task(s) AI_WORKING (e.g. %s)",
            len(working),
            working[0].get("task_id"),
        )
        return 0

    lock = read_lock()
    if lock:
        logging.info(
            "skip: dispatcher lock held pid=%s task=%s",
            lock.get("pid"),
            lock.get("task_id"),
        )
        return 0

    task = pick_next_task(statuses, status_order=status_order)
    if not task:
        logging.info("skip: no tasks in queue %s", statuses)
        return 0

    tid = task["task_id"]
    logging.info(
        "dispatch %s status=%s priority=%s row=%s",
        tid,
        task.get("status"),
        task.get("priority"),
        task.get("sheet_row"),
    )

    if dry_run:
        return run_agent(
            task,
            agent_bin=agent_bin,
            model=model,
            dry_run=True,
            terminal_mode=terminal_mode,
        )

    mode_label = "terminal" if terminal_mode != "inline" else "inline"
    write_lock(tid, pid=0 if mode_label == "terminal" else None, mode=mode_label)
    try:
        if mode_label == "inline":
            return run_agent(
                task,
                agent_bin=agent_bin,
                model=model,
                dry_run=False,
                terminal_mode=terminal_mode,
            )
        code = run_agent(
            task,
            agent_bin=agent_bin,
            model=model,
            dry_run=False,
            terminal_mode=terminal_mode,
        )
        return code
    finally:
        if mode_label == "inline":
            clear_lock()


def setup_logging(verbose: bool) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    level = logging.DEBUG if verbose else logging.INFO
    fmt = "%(asctime)s %(levelname)s %(message)s"
    handlers: list[logging.Handler] = [
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_DIR / "task_dispatcher.log", encoding="utf-8"),
    ]
    logging.basicConfig(level=level, format=fmt, handlers=handlers)


def parse_statuses(raw: str) -> list[str]:
    parts = [p.strip().upper() for p in re.split(r"[\s,]+", raw) if p.strip()]
    if not parts:
        raise ValueError("empty status list")
    return parts


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Dispatch one sheet task to Cursor CLI")
    parser.add_argument(
        "--interval",
        type=int,
        default=int(os.environ.get("TASK_DISPATCHER_INTERVAL", "300")),
        help="Seconds between polls when looping (default: 300)",
    )
    parser.add_argument(
        "--statuses",
        default=os.environ.get("TASK_DISPATCHER_STATUSES", DEFAULT_STATUSES),
        help=f"Comma-separated queue statuses (default: {DEFAULT_STATUSES})",
    )
    parser.add_argument(
        "--status-order",
        default=None,
        help="Dispatch precedence within queue (default: HUMAN_RESPONDED,TODO,REVIEW_SCRIPT_DONE)",
    )
    parser.add_argument("--agent-bin", default=None, help="Cursor CLI binary (default: agent on PATH)")
    parser.add_argument(
        "--model",
        default=os.environ.get("TASK_DISPATCHER_MODEL"),
        help="Model id for agent, or auto/default to omit --model (Auto). Env: TASK_DISPATCHER_MODEL",
    )
    parser.add_argument("--once", action="store_true", help="Run one poll then exit")
    parser.add_argument("--dry-run", action="store_true", help="Log only; do not spawn agent")
    parser.add_argument(
        "--inline",
        action="store_true",
        help="Run agent in this terminal (no new Terminal/iTerm window)",
    )
    parser.add_argument(
        "--terminal",
        choices=("terminal", "iterm", "inline"),
        default=None,
        help="macOS: open agent in Terminal.app, iTerm2, or inline (default: terminal on Darwin)",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    setup_logging(args.verbose)
    statuses = parse_statuses(args.statuses)
    if args.status_order:
        status_order = tuple(parse_statuses(args.status_order))
    else:
        status_order = DEFAULT_QUEUE

    agent_bin = resolve_agent_bin(args.agent_bin)
    model = resolve_model(args.model)
    terminal_mode = resolve_terminal_mode(
        inline_flag=args.inline,
        terminal_flag=args.terminal,
    )

    logging.info(
        "task_dispatcher repo=%s statuses=%s interval=%ss model=%s terminal=%s dry_run=%s",
        REPO_ROOT,
        statuses,
        args.interval,
        model or "Auto",
        terminal_mode,
        args.dry_run,
    )

    if args.once:
        return run_tick(
            statuses=statuses,
            status_order=status_order,
            agent_bin=agent_bin,
            model=model,
            dry_run=args.dry_run,
            terminal_mode=terminal_mode,
        )

    while True:
        code = run_tick(
            statuses=statuses,
            status_order=status_order,
            agent_bin=agent_bin,
            model=model,
            dry_run=args.dry_run,
            terminal_mode=terminal_mode,
        )
        if code != 0:
            logging.warning("agent exited with code %s", code)
        time.sleep(max(1, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
