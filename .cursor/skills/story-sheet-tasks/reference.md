# Sheet columns (tab: AI task)

| Column | Purpose |
|--------|---------|
| No. | Row number (display) |
| Task_ID | `task-####` |
| Task_Name / Task_Name/Screen_Name | Short title for AI |
| Description | Primary spec input |
| AI_Question | Current question awaiting human |
| Answer | Human reply (then human sets HUMAN_RESPONDED) |
| Rejected_Reason / Rejected_Reson | Human fills when Status is REJECTED (sheet may typo `Reson`) |
| Priority | High / Medium / Low |
| Status | Workflow state |
| Assigne | Owner |
| Task_Result | Short summary |
| Note | Optional notes |

## Status values

`TODO` → `AI_WORKING` → (`AI_NEED_CONFIRM` ↔ `HUMAN_RESPONDED`) → `AI_WORKING` → `AI_DONE` → human → `DONE`

Rejection path: `AI_DONE` (or review) → human `REJECTED` + `Rejected_Reason` → `AI_WORKING` → `AI_FIXED` → human

Optional: `AI_PENDING`, `REVIEWING` (human-driven).

Content pipeline (production): `SCRIPT_REVIEW_WAITING`, `REVIEW_SCRIPT_DONE`, `IMAGE_REVIEW_WATTING`.

## State diagram

```mermaid
stateDiagram-v2
  [*] --> TODO
  TODO --> AI_WORKING: start
  AI_WORKING --> AI_NEED_CONFIRM: ask
  AI_NEED_CONFIRM --> HUMAN_RESPONDED: human Answer + status
  HUMAN_RESPONDED --> AI_WORKING: start
  AI_WORKING --> AI_DONE: complete
  AI_DONE --> REJECTED: human reason
  REJECTED --> AI_WORKING: start reads Rejected_Reason
  AI_WORKING --> AI_FIXED: complete --fix
  AI_FIXED --> DONE: human approve
  AI_DONE --> DONE: human approve
```

## Spreadsheet

- ID: `1dVMdRlnHmjxBvON_lgAnx2mbk2NkhERnsTAovlW_rbQ`
- URL: https://docs.google.com/spreadsheets/d/1dVMdRlnHmjxBvON_lgAnx2mbk2NkhERnsTAovlW_rbQ/edit?gid=228815542
- Tab: `AI task` (gid `228815542`; override with `STORY_SHEET_TAB` if renamed)
- Service account: share spreadsheet as **Editor** with `client_email` from the JSON

## Environment variables

| Variable | Default |
|----------|---------|
| `GOOGLE_APPLICATION_CREDENTIALS` | `~/Workspace2/mcp/google-sheet/sheet-worker-496808-5276f71faac8.json` |
| `STORY_SPREADSHEET_ID` | `1dVMdRlnHmjxBvON_lgAnx2mbk2NkhERnsTAovlW_rbQ` |
| `STORY_SHEET_TAB` | `AI task` |
