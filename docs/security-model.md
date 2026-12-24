# Security model

DispatchBridge runs AI agents on your machine, so its defaults assume
tasks can be wrong, sloppy, or occasionally hostile — while staying
honest that no guard makes an untrusted task safe.

## Principles

1. **Human keeps the approval gate.** Dangerous action categories
   (`delete`, `send`, `payment`, `system`) and tasks declaring
   `approval: required` stop in `needs-approval/`. Approval is recorded
   out-of-band against the task's content hash
   (`.dispatchbridge/approvals.json`); a task file cannot approve itself,
   and editing an approved task invalidates the approval.
2. **Task content never reaches a shell.** Command adapters are argv
   arrays configured by the workspace owner, executed with `shell=False`.
   Placeholders (`{task_file}`, `{result_file}`, `{task_id}`, `{title}`,
   `{assignee}`, `{workspace}`) substitute inside single argv elements.
3. **Path fence.** Attachments and `output_path` must be
   workspace-relative. Absolute paths (POSIX or Windows), `~`, and any
   `..` component are rejected before execution.
4. **Allowlist, not blocklist.** A task can only be assigned to an agent
   named in `dispatchbridge.json`. Unknown assignees fail validation.
5. **Dry-run first.** `dispatchbridge run --dry-run` reports every
   decision and changes nothing. New workspaces default to the manual
   adapter, which executes nothing at all.
6. **Audit without secrets.** `audit.jsonl` records timestamps, events,
   exit codes, and durations — never environment variables or
   credentials. DispatchBridge stores no credentials and makes no
   network requests of its own.
7. **Separate artifacts from receipts.** Bridge-written receipts are
   confined to `results/receipts/`; rejection receipts use their own
   names, and existing output is not replaced by a rejected or duplicate
   task. Manual handoff is not completion: a person must accept the
   returned artifact and any configured verifier must pass.

## Limits

- The guard classifies by the declared `action`. A task declared
  `research` can still ask an agent to do something destructive in its
  body text. Review tasks from sources you do not fully trust, and give
  CLI agents the least privilege they support.
- The verify command is owner-configured code; treat `dispatchbridge.json`
  with the same care as a Makefile.
- Result files may quote your data. Check them before sharing.

See also [SECURITY.md](../SECURITY.md) for reporting.
