---
name: story-sheet-tasks
description: >-
  Executes story (kids YouTube video) tasks from Google Sheet tab "AI task"
  (Task_ID task-####). QA via AI_NEED_CONFIRM, artifacts in tasks/, updates via
  scripts/sheets_client.py. Use when user says làm task-1001, continue task,
  sheet task, list tasks TODO, REJECTED, sửa task, or AI_FIXED.
---

# story Sheet Task Workflow

## Configuration

| Item | Value |
|------|--------|
| Sheet tab | `AI task` |
| Spreadsheet ID | `1dVMdRlnHmjxBvON_lgAnx2mbk2NkhERnsTAovlW_rbQ` |
| Sheet URL | [AI task](https://docs.google.com/spreadsheets/d/1dVMdRlnHmjxBvON_lgAnx2mbk2NkhERnsTAovlW_rbQ/edit?gid=228815542) |
| Task_ID | `task-####` (lowercase), e.g. `task-1001` |
| Script | `scripts/sheets_client.py` |
| Artifacts | `tasks/<task_id>/` |
| Spec workflow | `document/skill_sheet_task_workflow_spec.md` |
| Video pipeline skill | `.cursor/skills/kids-youtube-story-video/SKILL.md` |
| Mood image skill | `.cursor/skills/tiktok-mood-image/SKILL.md` |
| Git branch | `develop` — commit when task work is done (if repo uses git) |
| Human | Sets `HUMAN_RESPONDED` after `Answer`; sets `REJECTED` + `Rejected_Reason`; sets `DONE` after review |

### Environment

```bash
export GOOGLE_APPLICATION_CREDENTIALS="$HOME/Workspace2/mcp/google-sheet/sheet-worker-496808-5276f71faac8.json"
export STORY_SPREADSHEET_ID="1dVMdRlnHmjxBvON_lgAnx2mbk2NkhERnsTAovlW_rbQ"
export STORY_SHEET_TAB="AI task"
```

Setup once:

```bash
python3 -m venv .venv-sheets
.venv-sheets/bin/pip install -r scripts/requirements-sheets.txt
```

Run CLI: `.venv-sheets/bin/python scripts/sheets_client.py <command>`

Auto-dispatch (optional): `.venv-sheets/bin/python scripts/task_dispatcher.py --once` — macOS mặc định mở **Terminal.app** mới để xem output agent; `--inline` chạy trong terminal hiện tại; `--terminal iterm` cho iTerm2.

Share the spreadsheet with the service account email as **Editor** (JSON field `client_email`).

## Status rules (strict)

| Status | AI may |
|--------|--------|
| `TODO` | `start` after user requests the task |
| `AI_WORKING` | Implement; or `ask` if blocked |
| `AI_NEED_CONFIRM` | **STOP** — no code changes for this task |
| `HUMAN_RESPONDED` | `start` then re-read Q&A; implement or `ask` again |
| `REJECTED` | `start` only if `Rejected_Reason` is filled; fix; then `complete --fix` |
| `SCRIPT_REVIEW_WAITING` | **STOP** — human reviews script1–3 on sheet |
| `IMAGE_REVIEW_WATTING` | **STOP** — human picks 1 of 4 mood images (`tiktok-mood-image` skill) |
| `REVIEW_SCRIPT_DONE` | `start` → video/podcast pipeline (scripts approved; read Description for script choice) |
| `AI_DONE` | **STOP** — human reviews |
| `AI_FIXED` | **STOP** — human re-reviews after rejection fix |
| `DONE` / `REVIEWING` | Do not modify unless user asks |

AI must **never** set `HUMAN_RESPONDED`, `REJECTED`, `REVIEWING`, `DONE`, or `REVIEW_SCRIPT_DONE` (human sets after script review).

Allowed AI terminal statuses: `AI_DONE` (`complete`) or `AI_FIXED` (`complete --fix`).

## Lấy task theo status (Python lọc sẵn)

**Không** để AI tự lọc trên sheet đầy đủ. Dùng lệnh **`fetch`** (bắt buộc status) — chỉ trả về task khớp filter.

| User nói | Lệnh |
|----------|------|
| *làm task todo* / *task TODO* | `fetch TODO --brief` |
| *task REJECTED* | `fetch REJECTED --brief` |
| *task TODO và REJECTED* | `fetch TODO,REJECTED --brief` |
| *task sẵn sàng làm video* | `fetch REVIEW_SCRIPT_DONE --brief` |
| *dispatcher queue* | `fetch TODO,HUMAN_RESPONDED,REVIEW_SCRIPT_DONE --brief` |
| *task chờ duyệt ảnh mood* | `fetch IMAGE_REVIEW_WATTING --brief` |
| *làm task-1001* (có ID) | `get task-1001` — **không** cần fetch |

```bash
.venv-sheets/bin/python scripts/sheets_client.py fetch TODO --brief
```

Output JSON:

```json
{
  "status_filter": ["TODO"],
  "count": 1,
  "tasks": [{ "task_id": "task-003", "task_name": "...", "status": "TODO", ... }]
}
```

Sau `fetch`: với từng `task_id` cần làm → **`get <task_id>`** (đủ Description) → **`start`** → implement.

**`list`** vẫn dùng được nhưng **bắt buộc** `--status`, `--status-in`, hoặc `--all`. Gọi `list` không filter → lỗi + gợi ý dùng `fetch`.

```bash
.venv-sheets/bin/python scripts/sheets_client.py list --status-in TODO,REJECTED,HUMAN_RESPONDED --brief
```

## When user says "làm task-1001" (or similar)

1. `get task-1001` — inspect `status`, `task_name`, `description`, `rejected_reason`, Q&A.
2. If `AI_NEED_CONFIRM`, `AI_DONE`, `AI_FIXED`, or `DONE` → explain and **stop** (unless user explicitly continues an allowed path).
3. If `TODO`, `HUMAN_RESPONDED`, `REJECTED`, or `REVIEW_SCRIPT_DONE` → `start task-1001` → `AI_WORKING`.
   - For `REJECTED`: read `Rejected_Reason`; `start` copies it into `spec.md`. If empty → stop.
4. Read `tasks/task-1001/spec.md`; use kids-youtube-story-video skill when task is video-related.
5. Missing info → `ask` → `AI_NEED_CONFIRM` → **stop** until human sets `HUMAN_RESPONDED`.
6. Implement per spec and repo conventions.
7. On success:
   - First completion: `complete task-1001 "summary" --files ...` → `AI_DONE`
   - After rejection fix: `complete task-1001 "summary" --files ... --fix` → `AI_FIXED`
   - Commit on **`develop`** referencing `task-1001` when user expects a commit

## Rejection loop (human-driven)

1. Human sets `REJECTED` and fills `Rejected_Reason`.
2. User: *"sửa task-1001"* → `get` → confirm `REJECTED` + non-empty `Rejected_Reason`.
3. `start task-1001` → address feedback.
4. `complete task-1001 "..." --fix --files ...` → `AI_FIXED`.
5. Human re-reviews → may set `DONE` or `REJECTED` again.

## CLI reference

```bash
.venv-sheets/bin/python scripts/sheets_client.py fetch TODO --brief
.venv-sheets/bin/python scripts/sheets_client.py fetch TODO,REJECTED,HUMAN_RESPONDED --brief
.venv-sheets/bin/python scripts/sheets_client.py list --status TODO --brief
.venv-sheets/bin/python scripts/sheets_client.py get task-1001
.venv-sheets/bin/python scripts/sheets_client.py start task-1001
.venv-sheets/bin/python scripts/sheets_client.py ask task-1001 "Câu hỏi?"
.venv-sheets/bin/python scripts/sheets_client.py complete task-1001 "summary" --files scripts/foo.py
.venv-sheets/bin/python scripts/sheets_client.py complete task-1001 "fixed per review" --fix --files scripts/foo.py
```

## Hard stops

- **No** bare `list` — use **`fetch <STATUS>`** or `list --status` / `list --status-in` (+ `--brief`).
- User *làm task todo* → **`fetch TODO --brief`**, không tải toàn sheet.
- Missing info → `ask` + stop.
- `REJECTED` with empty `Rejected_Reason` → stop.
- Never set `REJECTED`, `DONE`, or `HUMAN_RESPONDED`.
- Never commit service account JSON.
- **No** Google Sheets MCP — only `scripts/sheets_client.py`.

## More detail

[reference.md](reference.md) · [templates.md](templates.md)
