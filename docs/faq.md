# FAQ

**Is this an agent orchestrator?**
No. Orchestrators plan and coordinate agent teams. DispatchBridge only
moves task files through a guard, a state machine, and an adapter, with a
human approval gate and an audit trail. Pair it with whatever agents you
already use.

**Which assistants does it work with?**
Anything with a CLI (via the `command` adapter) and anything you can paste
text into (via the `manual` adapter). It does not require a specific
vendor, account, or API key.

**Why files instead of a database or server?**
Files are inspectable, diffable, syncable with tools you already have, and
work offline. The state of every task is visible with `ls`.

**What stops a task from deleting my files?**
Tasks declaring `action: delete` (or `send` / `payment` / `system`) wait
in `needs-approval/` until you approve that exact content. But the guard
trusts the declared category — review untrusted tasks and sandbox your
agents. See docs/security-model.md.

**Can two runners share one workspace?**
Claiming is an atomic rename, so a task is claimed once. Running two
runners against the same workspace is still not a supported topology in
v0.1; use one runner per workspace.

**Does it phone home?**
No telemetry, no network requests of its own. Configured CLI agents do
whatever they normally do.

**When is a manual task done?**
After the assistant returns its work, save it as `results/<id>.md`.
Review the acceptance criteria and run `dispatchbridge complete <id>`.
The task stays in `awaiting-result` if a configured verifier fails.

**How do I see what happened yesterday?**
`dispatchbridge status`, the artifact in `results/<id>.md`, the final
receipt in `results/receipts/<id>.md`, and `audit.jsonl` — one JSON
object per event, easy to grep or feed to your own tools.
