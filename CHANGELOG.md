# Changelog

All notable changes to DispatchBridge are documented here.
The format follows Keep a Changelog; versions follow semantic versioning.

## [Unreleased]

## [0.2.0] - 2026-12-24

### Changed

- Manual handoffs now enter `awaiting-result` instead of reporting
  completion when a prompt is generated. Save the returned work to
  `results/<id>.md`, review it, and use `dispatchbridge complete <id>`
  to accept it. A configured verify command must pass before `done`.
- Keep returned artifacts and final status receipts separate. Artifacts
  stay at `results/<id>.md`; receipts live in
  `results/receipts/<id>.md`. Rejected and duplicate tasks cannot replace
  earlier artifacts or receipts.
- Confine rejection receipts to their dedicated output directory and
  reject unsafe result paths.

### Upgrade notes

- In 0.1.0, a manual task marked `done` may only have been handed off,
  not completed or accepted. Review those tasks before treating them
  as accepted work.
- Existing task states and result files are not migrated automatically.
  Existing files are preserved; use the new receipt location for
  tasks run with 0.2.0.

## [0.1.0] - 2026-12-24

First public MVP.

### Added

- Task file format: Markdown + frontmatter (id, assignee, title, acceptance,
  approval, timeout, created_by, action, attachments), with JSON Schema.
- Guard: required-field validation, assignee allowlist, workspace path
  fence (rejects absolute paths and `..`), dangerous actions
  (delete / send / payment / system) held for human approval.
- Out-of-band human approval recorded by content hash; task files cannot
  approve themselves.
- State machine on disk: inbox → claimed → running → done / failed /
  needs-approval, atomic-rename claiming, content-hash deduplication.
- Adapters: `manual` (ready-to-paste prompt file for desktop-app assistants)
  and `command` (owner-configured argv template, no shell), plus optional
  owner-configured verify command.
- Results in `results/<id>.md` and append-only `audit.jsonl`.
- CLI: init / new / validate / run / status / approve / doctor, with
  `--dry-run` that changes nothing.
- Examples: minimal workspace and a multi-AI role template workspace
  (fictional data).
