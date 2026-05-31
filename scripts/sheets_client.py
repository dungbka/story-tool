#!/usr/bin/env python3
"""Google Sheets task tracker client for story workflow."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from google.oauth2 import service_account
from googleapiclient.discovery import build

REPO_ROOT = Path(__file__).resolve().parents[1]
TASKS_DIR = REPO_ROOT / "tasks"

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
DEFAULT_SPREADSHEET_ID = "1dVMdRlnHmjxBvON_lgAnx2mbk2NkhERnsTAovlW_rbQ"
DEFAULT_TAB = "AI task"
DEFAULT_CREDS = os.path.expanduser(
    "~/Workspace2/mcp/google-sheet/sheet-worker-496808-5276f71faac8.json"
)

STATUSES = frozenset(
    {
        "TODO",
        "AI_WORKING",
        "AI_NEED_CONFIRM",
        "AI_PENDING",
        "HUMAN_RESPONDED",
        "AI_DONE",
        "REJECTED",
        "AI_FIXED",
        "REVIEWING",
        "DONE",
    }
)

# Content pipeline statuses (script generation, etc.) — not AI task workflow
PRODUCTION_STATUSES = frozenset(
    {
        "SCRIPT_REVIEW_WAITING",
        "WRITE_SCRIPT_TODO",
        "REVIEW_SCRIPT_DONE",
        "IMAGE_REVIEW_WATTING",
    }
)

ALLOWED_STATUSES = STATUSES | PRODUCTION_STATUSES

REQUIRED_COLUMNS = [
    "No.",
    "Task_ID",
    "Task_Name",
    "Description",
    "AI_Question",
    "Answer",
    "Rejected_Reason",
    "Priority",
    "Status",
    "Assigne",
    "Task_Result",
]

OPTIONAL_COLUMNS = ["Note", "script1", "script2", "script3", "caption", "Topic"]

HEADER_ALIASES: dict[str, list[str]] = {
    "Task_Name": ["Task_Name", "Task_Name/Screen_Name"],
    "Rejected_Reason": ["Rejected_Reason", "Rejected_Reson"],
    "Topic": ["Topic", "Chủ đề", "Chu de", "Chu_de"],
    "script1": ["script1", "scrupt1"],
    "script2": ["script2", "scrupt2"],
    "script3": ["script3", "scrupt3"],
    "caption": ["caption", "Caption"],
}


def _creds_path() -> str:
    return os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", DEFAULT_CREDS)


def _spreadsheet_id() -> str:
    return os.environ.get("STORY_SPREADSHEET_ID", DEFAULT_SPREADSHEET_ID)


def _tab_name() -> str:
    return os.environ.get("STORY_SHEET_TAB", DEFAULT_TAB)


def _quote_tab(tab: str) -> str:
    escaped = tab.replace("'", "''")
    return f"'{escaped}'"


def _a1(tab: str, cell_range: str) -> str:
    return f"{_quote_tab(tab)}!{cell_range}"


def _service():
    path = _creds_path()
    if not os.path.isfile(path):
        raise FileNotFoundError(
            f"Credentials not found: {path}\n"
            "Set GOOGLE_APPLICATION_CREDENTIALS to your service account JSON."
        )
    creds = service_account.Credentials.from_service_account_file(path, scopes=SCOPES)
    return build("sheets", "v4", credentials=creds)


def _normalize_task_id(task_id: str) -> str:
    tid = task_id.strip().lower()
    if not re.fullmatch(r"task-\d+", tid):
        raise ValueError(f"Task_ID must match task-#### (e.g. task-1001), got: {task_id!r}")
    return tid


def _read_all_rows() -> tuple[list[str], list[list[str]]]:
    service = _service()
    tab = _tab_name()
    result = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=_spreadsheet_id(), range=_a1(tab, "A1:Z500"))
        .execute()
    )
    values = result.get("values", [])
    if not values:
        raise RuntimeError(f"Sheet {_quote_tab(tab)} is empty")
    headers = [h.strip() for h in values[0]]
    return headers, values[1:]


def _header_index(headers: list[str]) -> dict[str, int]:
    raw: dict[str, int] = {}
    for i, name in enumerate(headers):
        raw[name.strip()] = i
    index: dict[str, int] = {}
    for logical in REQUIRED_COLUMNS:
        candidates = HEADER_ALIASES.get(logical, [logical])
        found = next((raw[c] for c in candidates if c in raw), None)
        if found is None:
            raise RuntimeError(
                f"Missing column {logical!r} (tried {candidates}). Found: {headers}"
            )
        index[logical] = found
    for logical in OPTIONAL_COLUMNS:
        candidates = HEADER_ALIASES.get(logical, [logical])
        found = next((raw[c] for c in candidates if c in raw), None)
        if found is not None:
            index[logical] = found
    return index


def _index_to_a1(col_index: int) -> str:
    n = col_index + 1
    letters = ""
    while n:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def _cell(hmap: dict[str, int], logical: str, sheet_row: int) -> str:
    return f"{_index_to_a1(hmap[logical])}{sheet_row}"


def _row_to_task(headers_map: dict[str, int], row: list[str], sheet_row: int) -> dict[str, Any]:
    def col(name: str) -> str:
        idx = headers_map[name]
        return row[idx].strip() if idx < len(row) else ""

    task_id = col("Task_ID")
    return {
        "sheet_row": sheet_row,
        "no": col("No."),
        "task_id": task_id,
        "task_name": col("Task_Name"),
        "description": col("Description"),
        "ai_question": col("AI_Question"),
        "answer": col("Answer"),
        "rejected_reason": col("Rejected_Reason"),
        "priority": col("Priority"),
        "status": col("Status"),
        "assigne": col("Assigne"),
        "task_result": col("Task_Result"),
        "note": col("Note") if "Note" in headers_map else "",
        "topic": col("Topic") if "Topic" in headers_map else "",
        "script1": col("script1") if "script1" in headers_map else "",
        "script2": col("script2") if "script2" in headers_map else "",
        "script3": col("script3") if "script3" in headers_map else "",
        "caption": col("caption") if "caption" in headers_map else "",
    }


def get_task(task_id: str) -> dict[str, Any]:
    tid = _normalize_task_id(task_id)
    headers, rows = _read_all_rows()
    hmap = _header_index(headers)
    for i, row in enumerate(rows, start=2):
        task = _row_to_task(hmap, row, i)
        if task["task_id"].strip().lower() == tid:
            return task
    raise KeyError(f"Task not found: {tid}")


BRIEF_FIELDS = ("task_id", "task_name", "status", "priority", "sheet_row")


def _normalize_status_filter(status: str) -> str:
    return status.strip().upper()


def _parse_statuses(
    status: str | None = None,
    status_in: str | list[str] | None = None,
) -> frozenset[str] | None:
    found: set[str] = set()
    if status:
        found.add(_normalize_status_filter(status))
    if status_in:
        if isinstance(status_in, str):
            parts = re.split(r"[\s,]+", status_in.strip())
        else:
            parts = []
            for item in status_in:
                parts.extend(re.split(r"[\s,]+", item.strip()))
        for part in parts:
            if part:
                found.add(_normalize_status_filter(part))
    if not found:
        return None
    unknown = found - ALLOWED_STATUSES
    if unknown:
        raise ValueError(
            f"Unknown status filter(s): {sorted(unknown)}. "
            f"Allowed: {sorted(ALLOWED_STATUSES)}"
        )
    return frozenset(found)


def _project_task(
    task: dict[str, Any],
    *,
    brief: bool = False,
    fields: list[str] | None = None,
) -> dict[str, Any]:
    if fields:
        return {k: task[k] for k in fields if k in task}
    if brief:
        return {k: task[k] for k in BRIEF_FIELDS if k in task}
    return task


def list_tasks(
    status: str | None = None,
    *,
    status_in: str | list[str] | None = None,
    brief: bool = False,
    fields: list[str] | None = None,
) -> list[dict[str, Any]]:
    allowed = _parse_statuses(status, status_in)
    headers, rows = _read_all_rows()
    hmap = _header_index(headers)
    out: list[dict[str, Any]] = []
    for i, row in enumerate(rows, start=2):
        if not any(cell.strip() for cell in row):
            continue
        task = _row_to_task(hmap, row, i)
        if not task["task_id"]:
            continue
        row_status = _normalize_status_filter(task["status"]) if task["status"] else ""
        if allowed is not None:
            if not row_status or row_status not in allowed:
                continue
        out.append(_project_task(task, brief=brief, fields=fields))
    return out


def _update_cells(updates: list[tuple[str, str]]) -> None:
    service = _service()
    tab = _tab_name()
    data = [
        {"range": _a1(tab, cell), "values": [[value]]} for cell, value in updates
    ]
    (
        service.spreadsheets()
        .values()
        .batchUpdate(
            spreadsheetId=_spreadsheet_id(),
            body={"valueInputOption": "USER_ENTERED", "data": data},
        )
        .execute()
    )


def set_status(task_id: str, status: str) -> dict[str, Any]:
    status = status.strip().upper()
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"Invalid status {status!r}. Allowed: {sorted(ALLOWED_STATUSES)}")
    headers, _ = _read_all_rows()
    hmap = _header_index(headers)
    task = get_task(task_id)
    _update_cells([(_cell(hmap, "Status", task["sheet_row"]), status)])
    task["status"] = status
    return task


def set_fields(task_id: str, **fields: str) -> dict[str, Any]:
    headers, _ = _read_all_rows()
    hmap = _header_index(headers)
    task = get_task(task_id)
    updates: list[tuple[str, str]] = []
    for key, value in fields.items():
        header = {
            "ai_question": "AI_Question",
            "answer": "Answer",
            "task_result": "Task_Result",
            "assigne": "Assigne",
            "priority": "Priority",
            "rejected_reason": "Rejected_Reason",
            "note": "Note",
        }.get(key)
        if not header or header not in hmap:
            raise ValueError(f"Unknown or missing column for field: {key}")
        updates.append((_cell(hmap, header, task["sheet_row"]), value))
    _update_cells(updates)
    return get_task(task_id)


def task_dir(task_id: str) -> Path:
    return TASKS_DIR / _normalize_task_id(task_id)


def _write_spec(task: dict[str, Any]) -> Path:
    d = task_dir(task["task_id"])
    d.mkdir(parents=True, exist_ok=True)
    path = d / "spec.md"
    body = f"""# {task["task_id"].upper()}

## Task Name
{task["task_name"]}

## Goal
{task["description"] or "_See Description on sheet._"}

## Acceptance Criteria
- _Add concrete criteria before or during implementation._

## Related Files
- _List scripts/, projects/, or .cursor/skills/ paths after discovery._

## Constraints
- Follow story repo conventions (scripts/, projects/<slug>/, kids-youtube-story-video skill).
- See `document/skill_sheet_task_workflow_spec.md` for sheet workflow rules.
"""
    path.write_text(body, encoding="utf-8")
    return path


def _append_rejection_to_spec(task: dict[str, Any]) -> None:
    reason = (task.get("rejected_reason") or "").strip()
    if not reason:
        return
    d = task_dir(task["task_id"])
    path = d / "spec.md"
    block = f"\n## Rejection feedback (review)\n\n{reason}\n"
    if path.exists():
        text = path.read_text(encoding="utf-8")
        if "## Rejection feedback" not in text:
            path.write_text(text.rstrip() + block, encoding="utf-8")
    else:
        _write_spec(task)
        path.write_text(path.read_text(encoding="utf-8").rstrip() + block, encoding="utf-8")


def _append_discussion(task_id: str, question: str, answer: str | None = None) -> Path:
    d = task_dir(task_id)
    d.mkdir(parents=True, exist_ok=True)
    path = d / "discussion.md"
    if path.exists():
        content = path.read_text(encoding="utf-8")
        rounds = content.count("## Round ")
        n = rounds + 1
    else:
        content = f"# Discussion — {_normalize_task_id(task_id)}\n\n"
        n = 1
    block = f"## Round {n}\n\n### AI Question\n{question.strip()}\n\n"
    if answer:
        block += f"### Human Answer\n{answer.strip()}\n\n"
    path.write_text(content + block, encoding="utf-8")
    return path


def ask_human(task_id: str, question: str) -> dict[str, Any]:
    tid = _normalize_task_id(task_id)
    task = get_task(tid)
    if task["status"] not in {"AI_WORKING", "HUMAN_RESPONDED"}:
        raise RuntimeError(
            f"Cannot ask_human from status {task['status']!r}. "
            "Expected AI_WORKING or HUMAN_RESPONDED."
        )
    _append_discussion(tid, question)
    set_fields(tid, ai_question=question)
    return set_status(tid, "AI_NEED_CONFIRM")


def start_task(task_id: str) -> dict[str, Any]:
    tid = _normalize_task_id(task_id)
    task = get_task(tid)
    allowed = {"TODO", "HUMAN_RESPONDED", "REJECTED", "REVIEW_SCRIPT_DONE"}
    status = task["status"]
    if status == "HUMAN_RESPONED":
        status = "HUMAN_RESPONDED"
    if status not in allowed:
        raise RuntimeError(
            f"Cannot start {tid} from status {task['status']!r}. "
            f"Allowed: {sorted(allowed)}."
        )
    _write_spec(task)
    if status == "HUMAN_RESPONDED":
        _append_discussion(
            tid,
            task["ai_question"] or "(previous question)",
            task["answer"] or None,
        )
    if task["status"] == "REJECTED":
        if not (task.get("rejected_reason") or "").strip():
            raise RuntimeError(
                f"{tid} is REJECTED but Rejected_Reason is empty. "
                "Human must fill Rejected_Reason before AI can fix."
            )
        _append_rejection_to_spec(task)
    return set_status(tid, "AI_WORKING")


_SCRIPT_CHOICE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bscript\s*3\b|kịch\s*bản\s*3\b", re.I), "script3"),
    (re.compile(r"\bscript\s*2\b|kịch\s*bản\s*2\b", re.I), "script2"),
    (re.compile(r"\bscript\s*1\b|kịch\s*bản\s*1\b", re.I), "script1"),
)


def resolve_chosen_script(task: dict[str, Any]) -> tuple[str, str]:
    """Return (script_key, text) from task using Description + script1–3 columns."""
    desc = (task.get("description") or "").strip()
    key: str | None = None
    for pattern, name in _SCRIPT_CHOICE_PATTERNS:
        if pattern.search(desc):
            key = name
            break
    if not key:
        raise ValueError(
            "Description must specify script1, script2, or script3 "
            "(e.g. 'dùng script2', 'kịch bản 1')."
        )
    text = (task.get(key) or "").strip()
    if not text:
        raise ValueError(f"Column {key!r} is empty on sheet.")
    return key, text


def write_scripts_to_sheet(
    task_id: str,
    scripts: list[str],
    *,
    sheet_status: str = "SCRIPT_REVIEW_WAITING",
) -> dict[str, Any]:
    """Write script1–script3 and set production status (e.g. SCRIPT_REVIEW_WAITING)."""
    if len(scripts) != 3:
        raise ValueError(f"Expected exactly 3 scripts, got {len(scripts)}")
    tid = _normalize_task_id(task_id)
    headers, _ = _read_all_rows()
    hmap = _header_index(headers)
    for col in ("script1", "script2", "script3"):
        if col not in hmap:
            raise RuntimeError(
                f"Sheet missing column {col!r}. Add script1, script2, script3 to the tab."
            )
    task = get_task(tid)
    updates: list[tuple[str, str]] = [
        (_cell(hmap, "script1", task["sheet_row"]), scripts[0]),
        (_cell(hmap, "script2", task["sheet_row"]), scripts[1]),
        (_cell(hmap, "script3", task["sheet_row"]), scripts[2]),
    ]
    status = sheet_status.strip().upper()
    if status not in PRODUCTION_STATUSES and status not in STATUSES:
        raise ValueError(f"Invalid sheet_status {status!r}")
    updates.append((_cell(hmap, "Status", task["sheet_row"]), status))
    _update_cells(updates)
    return get_task(tid)


def write_caption_to_sheet(task_id: str, caption: str) -> dict[str, Any]:
    """Write a single TikTok caption to column `caption`."""
    text = caption.strip()
    if not text:
        raise ValueError("caption is empty")
    tid = _normalize_task_id(task_id)
    headers, _ = _read_all_rows()
    hmap = _header_index(headers)
    if "caption" not in hmap:
        raise RuntimeError("Sheet missing column 'caption'. Add caption to the tab.")
    task = get_task(tid)
    _update_cells([(_cell(hmap, "caption", task["sheet_row"]), text)])
    return get_task(tid)


def complete_task(
    task_id: str,
    summary: str,
    modified_files: list[str],
    *,
    sheet_status: str = "AI_DONE",
) -> dict[str, Any]:
    tid = _normalize_task_id(task_id)
    task = get_task(tid)
    if task["status"] != "AI_WORKING":
        raise RuntimeError(f"Cannot complete from status {task['status']!r}. Need AI_WORKING.")

    d = task_dir(tid)
    d.mkdir(parents=True, exist_ok=True)
    result = {
        "task_id": tid,
        "status": "done",
        "summary": summary,
        "modified_files": modified_files,
        "sheet_status": sheet_status,
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }
    (d / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    set_fields(tid, task_result=summary)
    return set_status(tid, sheet_status)


def _print_task(task: dict[str, Any]) -> None:
    print(json.dumps(task, indent=2, ensure_ascii=False))


def _print_fetch_result(
    tasks: list[dict[str, Any]],
    *,
    status_filter: list[str],
) -> None:
    print(
        json.dumps(
            {
                "status_filter": status_filter,
                "count": len(tasks),
                "tasks": tasks,
            },
            indent=2,
            ensure_ascii=False,
        )
    )


def fetch_tasks(
    status_filter: str,
    *,
    brief: bool = False,
    fields: list[str] | None = None,
) -> tuple[list[str], list[dict[str, Any]]]:
    """
    List tasks for one status or comma-separated statuses.
    status_filter is required (e.g. 'TODO' or 'TODO,REJECTED').
    """
    raw = status_filter.strip()
    if not raw:
        raise ValueError("status_filter is required (e.g. TODO or TODO,REJECTED)")
    parts = [p for p in re.split(r"[\s,]+", raw) if p]
    if len(parts) == 1:
        tasks = list_tasks(parts[0], brief=brief, fields=fields)
    else:
        tasks = list_tasks(status_in=parts, brief=brief, fields=fields)
    return parts, tasks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="story Google Sheets task client")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_get = sub.add_parser("get", help="Get one task by Task_ID")
    p_get.add_argument("task_id")

    p_fetch = sub.add_parser(
        "fetch",
        help="Download tasks filtered by status (required). Prefer over bare list.",
    )
    p_fetch.add_argument(
        "status_filter",
        help="One status or comma-separated list, e.g. TODO or TODO,REJECTED,HUMAN_RESPONDED",
    )
    p_fetch.add_argument(
        "--brief",
        action="store_true",
        help="Return only task_id, task_name, status, priority, sheet_row",
    )
    p_fetch.add_argument(
        "--fields",
        default=None,
        metavar="FIELDS",
        help="Comma-separated task keys to return",
    )

    p_list = sub.add_parser(
        "list",
        help="List tasks; requires --status, --status-in, or --all",
    )
    p_list.add_argument("--status", default=None, help="Filter by one Status value")
    p_list.add_argument(
        "--status-in",
        default=None,
        metavar="STATUSES",
        help="Multiple statuses, comma-separated",
    )
    p_list.add_argument(
        "--all",
        action="store_true",
        help="Return every task row (avoid on large sheets)",
    )
    p_list.add_argument(
        "--brief",
        action="store_true",
        help="Return only task_id, task_name, status, priority, sheet_row",
    )
    p_list.add_argument(
        "--fields",
        default=None,
        metavar="FIELDS",
        help="Comma-separated task keys to return",
    )

    p_start = sub.add_parser(
        "start",
        help="TODO | HUMAN_RESPONDED | REJECTED | REVIEW_SCRIPT_DONE -> AI_WORKING",
    )
    p_start.add_argument("task_id")

    p_status = sub.add_parser("status", help="Set Status column")
    p_status.add_argument("task_id")
    p_status.add_argument("status")

    p_ask = sub.add_parser("ask", help="Set AI_Question and AI_NEED_CONFIRM")
    p_ask.add_argument("task_id")
    p_ask.add_argument("question")

    p_scripts = sub.add_parser(
        "write-scripts",
        help="Write script1–3 and set SCRIPT_REVIEW_WAITING (production)",
    )
    p_scripts.add_argument("task_id")
    p_scripts.add_argument("script1")
    p_scripts.add_argument("script2")
    p_scripts.add_argument("script3")
    p_scripts.add_argument(
        "--status",
        default="SCRIPT_REVIEW_WAITING",
        help="Status after write (default: SCRIPT_REVIEW_WAITING)",
    )

    p_caption = sub.add_parser("write-caption", help="Write caption column for a task")
    p_caption.add_argument("task_id")
    p_caption.add_argument("caption", help="Full caption text (quote if spaces)")

    p_done = sub.add_parser("complete", help="Write result.json and set AI_DONE or AI_FIXED")
    p_done.add_argument("task_id")
    p_done.add_argument("summary")
    p_done.add_argument("--files", nargs="*", default=[], help="Modified file paths")
    p_done.add_argument(
        "--fix",
        action="store_true",
        help="After REJECTED remediation: set sheet status AI_FIXED",
    )

    args = parser.parse_args(argv)

    try:
        if args.cmd == "get":
            _print_task(get_task(args.task_id))
        elif args.cmd == "fetch":
            field_list = None
            if args.fields:
                field_list = [f.strip() for f in args.fields.split(",") if f.strip()]
            labels, tasks = fetch_tasks(
                args.status_filter,
                brief=args.brief,
                fields=field_list,
            )
            _print_fetch_result(tasks, status_filter=labels)
        elif args.cmd == "list":
            if not args.all and not args.status and not args.status_in:
                print(
                    "Error: list requires a status filter. Use:\n"
                    "  fetch TODO --brief\n"
                    "  list --status TODO --brief\n"
                    "  list --status-in TODO,REJECTED --brief\n"
                    "  list --all   (only if you need every row)\n",
                    file=sys.stderr,
                )
                return 1
            field_list = None
            if args.fields:
                field_list = [f.strip() for f in args.fields.split(",") if f.strip()]
            tasks = list_tasks(
                args.status,
                status_in=args.status_in,
                brief=args.brief,
                fields=field_list,
            )
            if args.status or args.status_in:
                labels = (
                    [args.status.strip().upper()]
                    if args.status
                    else [
                        p
                        for p in re.split(r"[\s,]+", args.status_in.strip())
                        if p
                    ]
                )
                _print_fetch_result(tasks, status_filter=labels)
            else:
                print(json.dumps(tasks, indent=2, ensure_ascii=False))
        elif args.cmd == "start":
            _print_task(start_task(args.task_id))
        elif args.cmd == "status":
            _print_task(set_status(args.task_id, args.status))
        elif args.cmd == "ask":
            _print_task(ask_human(args.task_id, args.question))
        elif args.cmd == "write-scripts":
            _print_task(
                write_scripts_to_sheet(
                    args.task_id,
                    [args.script1, args.script2, args.script3],
                    sheet_status=args.status,
                )
            )
        elif args.cmd == "write-caption":
            _print_task(write_caption_to_sheet(args.task_id, args.caption))
        elif args.cmd == "complete":
            sheet_status = "AI_FIXED" if args.fix else "AI_DONE"
            _print_task(
                complete_task(
                    args.task_id,
                    args.summary,
                    list(args.files or []),
                    sheet_status=sheet_status,
                )
            )
    except (KeyError, ValueError, RuntimeError, FileNotFoundError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
