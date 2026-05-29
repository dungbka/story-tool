# Task artifact templates

## spec.md

```markdown
# TASK-1001

## Task Name
<from sheet>

## Goal
<from Description + refinements>

## Acceptance Criteria
- ...

## Related Files
- scripts/...
- projects/<slug>/...

## Constraints
- Match story repo (kids-youtube-story-video skill when building videos).
- See document/skill_sheet_task_workflow_spec.md for workflow.

## Rejection feedback (review)

<from Rejected_Reason when Status was REJECTED — added by start>
```

## discussion.md

```markdown
# Discussion — task-1001

## Round 1

### AI Question
...

### Human Answer
...
```

Append new `## Round N` for each `ask` cycle. `scripts/sheets_client.py ask` appends automatically.

## result.json

```json
{
  "task_id": "task-1001",
  "status": "done",
  "summary": "added scene pipeline step",
  "modified_files": ["scripts/story_generate_images.py"],
  "sheet_status": "AI_DONE",
  "finished_at": "2026-05-27T12:00:00Z"
}
```

Written by `complete` command.
