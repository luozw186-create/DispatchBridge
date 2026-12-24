# Task format

A task is one Markdown file named `<id>.md` in a state directory
(`inbox/`, `claimed/`, …). It starts with a flat frontmatter block;
the body is the instruction text for the assigned agent.

```markdown
---
id: research-001
assignee: researcher
title: Compare three fictional note-taking apps
acceptance: A comparison table with sources exists
approval: auto
timeout: 900
created_by: human
action: research
attachments: [notes/brief.md]
---

Compare the three apps listed in the brief and cite sources.
```

## Fields

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Unique id, `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`; also the file name. |
| `assignee` | yes | Agent name; must be in the workspace config (`dispatchbridge.json`). |
| `title` | yes | One-line summary. |
| `acceptance` | yes | How completion is judged. Write it so a human can check it. |
| `approval` | no | `auto` (default) or `required` (always wait for a human). |
| `timeout` | no | Adapter timeout in seconds, 1–86400, default 600. |
| `created_by` | yes | Who or what created the task (`human`, an agent name, …). |
| `action` | no | `research` / `write` / `code` / `review` / `other`, or a dangerous category: `delete` / `send` / `payment` / `system`. |
| `attachments` | no | Workspace-relative paths the agent may read. Absolute paths, `~`, and `..` are rejected by the guard. |

Unknown fields are preserved and ignored (except `output_path`, which is
path-fenced like attachments). A machine-readable schema lives in
`schemas/task.schema.json`.

## Frontmatter subset

To stay dependency-free, the parser supports flat `key: value` lines,
inline lists `[a, b]`, quoted strings, and `#` comments. Nested mappings
are not part of the format.

## Lifecycle

```
inbox ──guard──▶ claimed ──▶ running ─────────────▶ done / failed (command)
  │                            └─ manual ─▶ awaiting-result ──complete──▶ done
  ├─ invalid / duplicate ────────────────────────▶ failed
  └─ dangerous / approval: required ─────────────▶ needs-approval ──approve──▶ inbox
```

- Claiming is an atomic rename, so concurrent runners cannot take the
  same task twice.
- A task whose ID or content hash matches existing work is rejected as a
  duplicate. Existing output names are never reused by a new dispatch.
- Artifacts live in `results/<id>.md`; final receipts live in
  `results/receipts/<id>.md`. Rejections have independent receipts in
  `results/receipts/rejected/`. Every transition is appended to
  `audit.jsonl`.
- A manual handoff only creates a prompt and a pending state. Return
  a non-empty artifact, check its criteria, then run
  `dispatchbridge complete <id>`. A configured verifier must pass
  before the task moves to `done`.
- `dispatchbridge approve <id>` records a human approval against the
  task's exact content hash and requeues it. Editing the task afterwards
  changes the hash and the approval no longer applies.
