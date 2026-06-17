# Task Dispatcher — hướng dẫn sử dụng

Script `task_dispatcher.py` tự động lấy task từ Google Sheet tab **AI task**, gọi **Cursor CLI** (`agent`) làm từng task một trong **cùng terminal** bạn chạy lệnh, rồi chuyển task tiếp theo khi xong.

Workflow sheet đầy đủ: [.cursor/skills/story-sheet-tasks/SKILL.md](../.cursor/skills/story-sheet-tasks/SKILL.md)

---

## Yêu cầu

| Thành phần | Ghi chú |
|------------|---------|
| Python venv | `.venv-sheets` + `scripts/requirements-sheets.txt` |
| Google Sheet | Service account có quyền **Editor** trên spreadsheet |
| Cursor CLI | `agent` hoặc `cursor-agent` trên `PATH` (thường `~/.local/bin/agent`) |
| API key | `CURSOR_API_KEY` trong `.env` (xem [.env.example](../.env.example)) |

---

## Cài đặt một lần

```bash
cd /path/to/story

python3 -m venv .venv-sheets
.venv-sheets/bin/pip install -r scripts/requirements-sheets.txt
```

Biến môi trường (có thể ghi trong `.env` ở root repo):

```bash
export GOOGLE_APPLICATION_CREDENTIALS="$HOME/.../sheet-worker-....json"
export STORY_SPREADSHEET_ID="1dVMdRlnHmjxBvON_lgAnx2mbk2NkhERnsTAovlW_rbQ"
export STORY_SHEET_TAB="AI task"

# Cursor CLI
export CURSOR_API_KEY="..."
```

---

## Chạy nhanh

### Dành cho Cursor CLI (`agent`):
```bash
# Thử: xem sẽ dispatch task nào, không chạy agent
.venv-sheets/bin/python scripts/task_dispatcher.py --once --dry-run

# Chạy thật: loop liên tục (mở một terminal, để chạy — log agent hiện ở đây)
.venv-sheets/bin/python scripts/task_dispatcher.py

# Chỉ dispatch một task rồi thoát
.venv-sheets/bin/python scripts/task_dispatcher.py --once
```

- **Dispatcher** (poll, skip, dispatch): stdout + `logs/task_dispatcher.log`
- **Agent** (làm task): cùng terminal, output trực tiếp từ `agent`
- Prompt lưu tại `tasks/.dispatcher_prompt.txt` (debug)

### Dành cho Antigravity CLI (`agy`):
```bash
# Thử: xem sẽ dispatch task nào, không chạy agent
.venv-sheets/bin/python scripts/task_dispatcher_antigravity.py --once --dry-run

# Chạy thật: loop liên tục
.venv-sheets/bin/python scripts/task_dispatcher_antigravity.py

# Hoặc dùng runner script shell:
./scripts/run-task-dispatcher-antigravity.sh
```

- **Dispatcher** (poll, skip, dispatch): stdout + `logs/task_dispatcher_antigravity.log`
- Prompt lưu tại `tasks/.dispatcher_antigravity_prompt.txt` (debug)


---

## Task nào được lấy?

### Cột Assigne

Chỉ các dòng có **Assigne = `AI`** (đổi bằng `--assignee` hoặc `TASK_DISPATCHER_ASSIGNEE`).

### Status trong queue (mặc định)

`TODO`, `HUMAN_RESPONDED`, `REJECTED`, `REVIEW_SCRIPT_DONE`, `WATTING_PUBLISH`, `WATTING_EXPORT`

### Thứ tự ưu tiên (mặc định)

1. `HUMAN_RESPONDED`
2. `REJECTED`
3. `TODO`
4. `REVIEW_SCRIPT_DONE`
5. `WATTING_PUBLISH`
6. `WATTING_EXPORT`

Trong cùng mức status: cột **Priority** (số nhỏ / urgent / high trước), rồi **sheet_row** (dòng trên trước).

### Không chạy song song

Dispatcher **bỏ qua** lần poll nếu:

- Có bất kỳ task nào đang **AI_WORKING** trên sheet, hoặc
- File lock `tasks/.dispatcher.lock` còn (agent đang chạy).

---

## Vòng lặp: idle 2 phút vs task tiếp theo ngay

| Tình huống | Hành vi |
|------------|---------|
| Vừa xong 1 task | Poll queue **ngay**, dispatch task kế nếu có |
| Không có task / đang AI_WORKING / lock | **Ngủ 2 phút** (120s) rồi poll lại |
| Đổi thời gian idle | `--interval 600` hoặc `TASK_DISPATCHER_INTERVAL=600` |

Sau mỗi task, log ví dụ: `task-053 sheet status after agent: AI_DONE`

---

## Agent làm gì?

- Đọc skill workflow sheet + skill con (cột **Skill**)
- `get task-####` → `start` (nếu được) → làm theo Description → `complete` hoặc `ask`

Chi tiết: skill **story-sheet-tasks**.

### `WATTING_EXPORT` (copy file, không gọi agent)

Dispatcher / CLI copy **Final_file** → `output/<skill>/`, rồi sheet **EXPORT_DONE**:

| Skill (cột Skill) | Thư mục đích |
|-------------------|--------------|
| `tiktok-mood-image` | `output/tiktok-mood-image/` |
| `podcast-tam-su` | `output/podcast-tam-su/` |
| `kids-youtube-story-video` hoặc `kid-youtube-story` | `output/kid-youtube-story/` |

Tên file đích: `task-####__<tên-file-gốc>` (tránh trùng).

```bash
.venv-sheets/bin/python scripts/sheets_client.py export-final task-010
.venv-sheets/bin/python scripts/task_export_final.py --all-waiting
```

---


## Tùy chọn dòng lệnh

| Flag | Mô tả |
|------|--------|
| `--once` | Một lần poll + tối đa một task, rồi thoát |
| `--dry-run` | Chỉ log task/prompt, không spawn agent |
| `--interval N` | Giây chờ khi **idle** (mặc định **120**) |
| `--statuses A,B,C` | Danh sách status trong queue |
| `--status-order A,B,C` | Thứ tự ưu tiên status |
| `--assignee AI` | Lọc cột Assigne |
| `--agent-bin PATH` | Binary Cursor CLI |
| `--model NAME` | Model `agent`; `auto` = Auto |
| `-v` / `--verbose` | Log debug |

---

## Biến môi trường

| Biến | Mặc định | Ý nghĩa |
|------|----------|---------|
| `GOOGLE_APPLICATION_CREDENTIALS` | — | JSON service account |
| `STORY_SPREADSHEET_ID` | (skill) | ID spreadsheet |
| `STORY_SHEET_TAB` | `AI task` | Tên tab |
| `CURSOR_API_KEY` | — | API key Cursor |
| `CURSOR_AGENT_BIN` | `agent` | Đường dẫn CLI |
| `TASK_DISPATCHER_INTERVAL` | `120` | Giây sleep khi idle |
| `TASK_DISPATCHER_STATUSES` | Xem trên | Queue status |
| `TASK_DISPATCHER_ASSIGNEE` | `AI` | Lọc Assigne |
| `TASK_DISPATCHER_MODEL` | (không set) | Model `agent` |

---

## File tạo ra khi chạy

| Path | Vai trò |
|------|---------|
| `tasks/.dispatcher.lock` | Khóa khi đang chạy 1 task |
| `tasks/.dispatcher_prompt.txt` | Prompt gửi agent (debug) |
| `logs/task_dispatcher.log` | Log dispatcher |
| `tasks/task-####/` | Spec, discussion, result |

---

## Xử lý sự cố

### Dispatcher không lấy task

- **Assigne = AI**, **Status** trong queue.
- Task khác **AI_WORKING**? Đợi hoặc sửa sheet.
- `tasks/.dispatcher.lock` sót sau crash? Xóa nếu chắc không còn agent.

### `Cursor CLI not found`

```bash
which agent
export CURSOR_AGENT_BIN="$HOME/.local/bin/agent"
```

### Chạy hai dispatcher cùng lúc

Không nên — chỉ một process loop.

---

## Liên quan

| Công cụ | Lệnh / file |
|---------|-------------|
| Sheet CLI | `scripts/sheets_client.py` |
| Skill workflow | `.cursor/skills/story-sheet-tasks/SKILL.md` |
