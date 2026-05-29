# Mô tả yêu cầu: Skill + Google Sheets Task Workflow

> **Cách dùng:** Copy toàn bộ (hoặc các section cần) vào prompt khi yêu cầu AI tạo skill + script cho **dự án khác**. Thay các placeholder `{{...}}` bằng giá trị thực tế của dự án đó.

---

## 1. Mục tiêu

Tạo **Cursor Agent Skill** (project skill trong `.cursor/skills/`) và **script Google Sheets API** để:

- Đọc task từ Google Sheet theo `Task_ID` (ví dụ `task-1001`)
- Thực thi code theo `Task_Name` + `Description`
- Có vòng **QA human-in-the-loop** (không được đoán khi thiếu thông tin)
- Ghi artifact local `tasks/<task_id>/`
- Cập nhật cột `Status` trên sheet qua script (không dùng Google Sheets MCP)

**Không** nhúng credentials vào git. **Không** dùng MCP Google Sheets — chỉ **Sheets API + Service Account JSON** local.

---

## 2. Thông tin dự án (điền placeholder)

| Mục | Giá trị dự án này |
|-----|-------------------|
| Tên repo / skill | `{{project-name}}` → skill: `{{project-name}}-sheet-tasks` |
| Ngôn ngữ / stack | `{{e.g. Flutter, Node, Python}}` |
| Tài liệu spec kỹ thuật | `{{e.g. document/screen_design.md}}` |
| Nhánh git commit | `{{develop}}` — commit **trực tiếp** khi AI xong task |
| Tab Google Sheet | `{{Task list AI}}` |
| Spreadsheet ID | `{{spreadsheet_id_from_url}}` |
| Đường dẫn SA JSON (ngoài repo) | `{{/path/to/service-account.json}}` |
| Format Task_ID | `task-####` (chữ thường, regex `task-\d+`) |
| Service account email | `{{xxx@xxx.iam.gserviceaccount.com}}` |

---

## 3. Cấu trúc cột Sheet (header row 1)

| Cột | Mô tả |
|-----|--------|
| No. | STT hiển thị |
| Task_ID | Khóa: `task-1001` |
| Task_Name / Task_Name/Screen_Name | Tiêu đề ngắn |
| Description | Spec đầu vào cho AI |
| AI_Question | Câu hỏi đang chờ human |
| Answer | Human điền; sau đó human đổi status |
| Rejected_Reason | Human điền khi Status = `REJECTED` |
| Priority | `High` \| `Medium` \| `Low` |
| Status | State machine (mục 4) |
| Assigne | Người/phía phụ trách |
| Task_Result | Tóm tắt ngắn; chi tiết → `result.json` |

Script phải hỗ trợ **alias header** nếu tên cột khác (ví dụ `Task_Name/Screen_Name` → logical `Task_Name`).

---

## 4. Status — state machine (bắt buộc)

### Giá trị Status

```
TODO
AI_WORKING
AI_NEED_CONFIRM
AI_PENDING          # optional — định nghĩa rõ nếu dùng
HUMAN_RESPONDED
AI_DONE
REJECTED            # human + Rejected_Reason
AI_FIXED            # AI after fixing REJECTED (complete --fix)
REVIEWING           # optional — human
DONE
```

### Quy tắc

| Status | AI được phép |
|--------|----------------|
| `TODO` | Chỉ `start` khi user yêu cầu làm task |
| `AI_WORKING` | Implement; hoặc `ask` nếu thiếu info |
| `AI_NEED_CONFIRM` | **DỪNG** — không sửa code task đó |
| `HUMAN_RESPONDED` | Human **tự đổi** status trên sheet sau khi điền `Answer` |
| `AI_DONE` | AI kết thúc; **chờ human review** |
| `REJECTED` | Human set + điền `Rejected_Reason`; AI `start` đọc reason rồi sửa |
| `AI_FIXED` | AI xong sau khi sửa rejection (`complete --fix`) |
| `DONE` | **Chỉ human** set sau review |

### Chuyển trạng thái

- User: *"làm task-1001"* → `get` → nếu `TODO` hoặc `HUMAN_RESPONDED` → `start` → `AI_WORKING`
- Thiếu info / cần confirm → `ask` → ghi `AI_Question` + `AI_NEED_CONFIRM` → **STOP**
- Human: điền `Answer` + đổi `HUMAN_RESPONDED` (thủ công trên sheet)
- User: *"tiếp tục task-1001"* → `start` → đọc Q&A → implement hoặc `ask` lại
- Xong implement → `complete` → `AI_DONE` + `Task_Result` + `result.json`
- Human reject → `REJECTED` + `Rejected_Reason` (thủ công)
- User: sửa task → `start` (từ `REJECTED`) → implement → `complete --fix` → `AI_FIXED`
- Human review xong → `DONE` (thủ công)

### AI **không được** set

- `HUMAN_RESPONDED`
- `REJECTED`
- `REVIEWING`
- `DONE`

---

## 5. Artifact local: `tasks/<task_id>/`

Mỗi task có folder `tasks/task-1001/`:

### `spec.md`

```markdown
# TASK-1001

## Task Name
...

## Goal
...

## Acceptance Criteria
- ...

## Related Files
- ...

## Constraints
- ...
```

Tạo/cập nhật khi `start`; refine trước khi code.

### `discussion.md`

- Source of truth cho hội thoại AI ↔ human
- Mỗi lần `ask` → append `## Round N` + `### AI Question` (+ `### Human Answer` khi có)
- Sheet giữ câu hỏi/đáp **vòng hiện tại**; lịch sử đầy đủ trong file

### `result.json`

```json
{
  "task_id": "task-1001",
  "status": "done",
  "summary": "...",
  "modified_files": ["path/to/file"],
  "sheet_status": "AI_DONE",
  "finished_at": "ISO-8601 UTC"
}
```

Ghi khi `complete`.

---

## 6. Script API (`scripts/sheets_client.py`)

### Environment

```bash
export GOOGLE_APPLICATION_CREDENTIALS="{{path/to/sa.json}}"
export {{PROJECT_PREFIX}}_SPREADSHEET_ID="{{spreadsheet_id}}"
export {{PROJECT_PREFIX}}_SHEET_TAB="{{tab_name}}"
```

### CLI tối thiểu

| Lệnh | Hành vi |
|------|---------|
| `get <task_id>` | Đọc một dòng (đủ cột) |
| `fetch STATUS --brief` | **Bắt buộc filter** — một hoặc nhiều status (`TODO` hoặc `TODO,REJECTED`); JSON có `status_filter`, `count`, `tasks` |
| `list --status-in S1,S2 --brief` | Python lọc nhiều status; JSON gọn |
| `list --status STATUS --brief` | Lọc một status + output gọn |
| `list --fields task_id,status` | Chỉ các field chỉ định |
| `list` (không filter) | **Từ chối** — phải dùng `fetch` hoặc `--status` / `--status-in` / `--all` |
| `start <task_id>` | `TODO` \| `HUMAN_RESPONDED` → `AI_WORKING`; tạo `spec.md` |
| `ask <task_id> "<question>"` | `AI_Question` + `AI_NEED_CONFIRM` + append `discussion.md` |
| `complete <task_id> "<summary>" --files a b` | `result.json` + `AI_DONE` + `Task_Result` |
| `complete ... --fix` | `result.json` + `AI_FIXED` (sau REJECTED) |
| `start` từ `REJECTED` | Cần `Rejected_Reason` non-empty; ghi vào `spec.md` |
| `status <task_id> <STATUS>` | Chỉ khi cần; ưu tiên start/ask/complete |

### Lọc task & token (bắt buộc khi sheet lớn)

1. Script **tải** range `A1:Z500` từ API (một lần mỗi lệnh).
2. **Lọc status trong Python** — không đưa toàn bộ sheet vào context AI.
3. Agent **bắt buộc** `--status-in` + `--brief` khi user yêu cầu nhiều task theo status.
4. Sau `list --brief`, gọi `get <task_id>` từng task cần làm.

```bash
python scripts/sheets_client.py list --status-in TODO,REJECTED,HUMAN_RESPONDED --brief
```

`--brief`: `task_id`, `task_name`, `status`, `priority`, `sheet_row`.

### Kỹ thuật

- Python 3 + `google-auth` + `google-api-python-client`
- Scope: `https://www.googleapis.com/auth/spreadsheets`
- Tab có dấu cách: A1 notation `'{{tab}}'!A1:Z500`
- Venv: `.venv-sheets/` — **gitignore**
- Chỉ **Google Sheets API** (không bắt buộc Drive API nếu chỉ thao tác spreadsheet ID cố định)

---

## 7. Cursor Skill (`.cursor/skills/{{skill-name}}/`)

### Cấu trúc file

```
.cursor/skills/{{skill-name}}/
├── SKILL.md        # workflow chính + CLI + hard stops
├── reference.md    # cột sheet + diagram
└── templates.md    # mẫu spec / discussion / result.json
```

### Frontmatter `SKILL.md`

```yaml
---
name: {{skill-name}}
description: >-
  Executes {{project}} tasks from Google Sheet tab "{{tab}}".
  Task_ID task-####, QA via AI_NEED_CONFIRM, artifacts in tasks/,
  scripts/sheets_client.py, commits to {{branch}}.
  Use when user says làm task-1001, continue task, sheet task, ...
---
```

### Nội dung bắt buộc trong SKILL.md

1. Bảng config (tab, Task_ID, script path, branch git)
2. Bảng **Status rules (strict)** — cột “AI may”
3. Section **Listing tasks** — bắt buộc `--status-in` + `--brief` khi lọc nhiều task
4. Workflow khi user nói *"làm task-XXXX"*
5. **Hard stops:** không `list` không filter; thiếu info → ask; không set DONE
6. Link `reference.md`, `templates.md`
7. Lệnh venv + CLI copy-paste được

### Không tạo

- Google Sheets MCP trong Cursor
- Copy service account JSON vào repo

---

## 8. Git & bảo mật

`.gitignore` thêm:

```
.venv-sheets/
*-sa.json
**/google-sheet/*.json
```

Commit skill + script + `tasks/README.md` + `tasks/.gitkeep` lên `{{develop}}`.

---

## 9. Prompt mẫu (copy cho dự án mới)

```text
Hãy tạo skill Cursor + script Google Sheets API theo spec trong document/skill_sheet_task_workflow_spec.md
(và điền các giá trị sau):

- Project: {{tên dự án}}
- Skill name: {{project}}-sheet-tasks
- Tab sheet: {{Task list AI}}
- Spreadsheet ID: {{id}}
- SA JSON path: {{path}} (ngoài repo)
- Spec doc trong repo: {{path/to/spec.md}}
- Git branch: develop
- Stack: {{Flutter / ...}}

Quy tắc đã chốt:
- Task_ID: task-####
- Human tự set HUMAN_RESPONDED trên sheet
- AI chỉ tới AI_DONE hoặc AI_FIXED (--fix); human set REJECTED + Rejected_Reason; human set DONE sau review
- List nhiều task: `list --status-in TODO,REJECTED,HUMAN_RESPONDED --brief`
- Commit trực tiếp develop
- Không dùng Google Sheets MCP; dùng Sheets API + Service Account
- Thiếu thông tin → ask + AI_NEED_CONFIRM + dừng task
- Artifacts: tasks/task-XXX/spec.md, discussion.md, result.json

Hãy test scripts/sheets_client.py list sau khi tạo.
```

---

## 10. Checklist nghiệm thu

- [ ] `list --status-in TODO,REJECTED --brief` trả JSON gọn, đúng filter
- [ ] `list` / `get` đọc đúng tab và header (kể cả alias cột)
- [ ] `start` từ `TODO` → `AI_WORKING` + `spec.md`
- [ ] `ask` → `AI_NEED_CONFIRM` + không implement tiếp
- [ ] `complete` → `AI_DONE` + `result.json`
- [ ] `REJECTED` + reason → `start` → `complete --fix` → `AI_FIXED`
- [ ] Skill có hard stop và không set `DONE` / `HUMAN_RESPONDED`
- [ ] JSON credentials không nằm trong git
- [ ] Agent commit lên `{{develop}}` khi hoàn thành task

---

## 11. Tham chiếu implementation (kid-st)

Dự án mẫu đã triển khai:

| Thành phần | Đường dẫn |
|------------|-----------|
| Skill | `.cursor/skills/kid-st-sheet-tasks/` |
| Script | `scripts/sheets_client.py` |
| Tasks | `tasks/` |
| Spec doc này | `document/skill_sheet_task_workflow_spec.md` |

Có thể diff repo kid-st khi tạo dự án mới thay vì viết lại từ đầu.
