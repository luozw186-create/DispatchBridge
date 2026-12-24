# DispatchBridge

[中文版](README.zh-CN.md)

A file-based dispatch bridge for people who run several AI assistants at once:
drop a task file in an inbox, a guard validates it, the assigned agent picks
it up, and the result comes back with an audit trail — you keep the approval
gate.

No server, no database, no account, no API key required to try it.
Python 3.11+, standard library only, zero runtime dependencies.

## Why

If you use more than one AI assistant — a coding CLI, a desktop chat app, a
research tool — work handoffs usually happen by copy-paste, with no record of
who was asked to do what, whether it was approved, or how "done" was judged.

DispatchBridge makes the handoff a file protocol instead:

- **Task = one Markdown file** with frontmatter: assignee, acceptance
  criteria, action category, timeout.
- **Guard before execution**: field validation, assignee allowlist, path
  fence, and dangerous actions (delete / send / payment / system) always
  wait for human approval. A task file cannot approve itself.
- **State machine on disk**: `inbox → claimed → running → done / failed`
  (manual handoffs pass through `awaiting-result`; gated tasks wait in
  `needs-approval`), claimed by atomic rename, deduplicated by content hash
  and task ID.
- **Adapters**: `manual` writes a ready-to-paste prompt for desktop-app
  assistants; `command` runs any CLI agent from an argv template
  (never a shell string, task content is never shell-concatenated).
- **Results + audit**: `results/<id>.md` holds a returned artifact;
  `results/receipts/<id>.md` records the final outcome, separately from
  that artifact. Manual handoffs need explicit human acceptance; an
  optional owner-configured verify command must also pass. All transitions
  go into append-only `audit.jsonl`.

It is deliberately not an orchestrator, not a kanban board, and not a
terminal multiplexer. It only does dispatch, guarding, and acceptance.

## Quick start (5 minutes)

```bash
git clone <this-repo> && cd dispatchbridge
python3 -m venv .venv && . .venv/bin/activate
pip install -e .

dispatchbridge init ~/my-workspace
cd ~/my-workspace
dispatchbridge new --id hello-1 --assignee assistant \
  --title "Summarize the meeting notes" \
  --acceptance "A 5-bullet summary exists in results/" \
  --action research \
  --body "Summarize the fictional notes in notes/meeting.md."
dispatchbridge run --dry-run   # see what would happen, change nothing
dispatchbridge run             # writes prompts/hello-1.prompt.md; awaiting-result
dispatchbridge status
dispatchbridge doctor
```

Paste `prompts/hello-1.prompt.md` into your desktop assistant. Save its
returned work as `results/hello-1.md`, review it against the acceptance
criteria, then run `dispatchbridge complete hello-1` yourself. Only then
can the task become `done`; any configured verifier must also pass.

Alternatively, configure a CLI agent in `dispatchbridge.json`:

```json
{
  "agents": {
    "assistant": {"adapter": "manual"},
    "coder": {
      "adapter": "command",
      "argv": ["your-agent-cli", "--task-file", "{task_file}"],
      "verify_argv": ["python3", "-m", "unittest", "discover"]
    }
  }
}
```

Dangerous work waits for you:

```bash
dispatchbridge new --id cleanup-1 --assignee assistant --action delete \
  --title "Delete old drafts" --acceptance "Drafts removed" \
  --body "Delete the fictional draft files."
dispatchbridge run            # -> needs-approval, nothing executed
dispatchbridge approve cleanup-1
dispatchbridge run            # now it hands off; manual completion is still required
```

See [examples/minimal](examples/minimal) for a copy-and-run workspace and
[examples/multi-ai-workspace](examples/multi-ai-workspace) for a role-based
template (coordinator / researcher / builder / reviewer, journal and quota
ledger skeletons — all example data is fictional).

## Task format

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

Full spec: [docs/task-format.md](docs/task-format.md).
Security model: [docs/security-model.md](docs/security-model.md).
Writing adapters: [docs/adapters.md](docs/adapters.md).
FAQ: [docs/faq.md](docs/faq.md).

## Safety defaults

- New workspaces default to the manual adapter: nothing executes on its own.
- `--dry-run` never changes files.
- Task content never enters a shell string; commands are argv arrays
  configured by the workspace owner.
- Attachments must be workspace-relative; absolute paths and `..` are rejected.
- No telemetry, no network requests of its own.

Do not run task files from people you do not trust: a task can ask a
configured CLI agent to do real work on your machine. See
[SECURITY.md](SECURITY.md).

## Development

```bash
PYTHONPATH=src:. python3 -m unittest discover -s tests -v
```

## Roadmap

Driven by real issues, roughly: quota-aware routing suggestions, scheduled
tasks and retries, launchd/systemd service installers, more community
adapters, a read-only local status page.

## License

MIT — see [LICENSE](LICENSE).
