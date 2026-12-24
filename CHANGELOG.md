# Changelog

All notable changes to DispatchBridge are documented here.
The format follows Keep a Changelog; versions follow semantic versioning.

## [Unreleased]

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
