# Adapters

An adapter receives a validated task and runs it for one configured agent.

## Built-in adapters

### manual

For desktop-app assistants without a CLI. Writes
`prompts/<id>.prompt.md` — title, instructions, acceptance criteria —
ready to paste into the app. The task moves to `awaiting-result/`; no
completed-result receipt is written at handoff. The human saves the
returned work in `results/<id>.md`, checks the acceptance criteria,
and runs `dispatchbridge complete <id>`. If `verify_argv` is configured,
it must pass as well; failed verification leaves the task awaiting a
result. A missing or blank artifact cannot be accepted.

```json
{"agents": {"assistant": {"adapter": "manual"}}}
```

### command

Runs any CLI agent from an owner-configured argv template:

```json
{
  "agents": {
    "coder": {
      "adapter": "command",
      "argv": ["your-agent-cli", "--task-file", "{task_file}"],
      "verify_argv": ["python3", "-m", "unittest", "discover"]
    }
  }
}
```

Placeholders: `{task_file}`, `{result_file}`, `{task_id}`, `{title}`,
`{assignee}`, `{workspace}`. They substitute inside single argv elements;
there is no shell. `verify_argv` is optional: if it exits non-zero, the
task is marked failed even if the agent exited cleanly — the agent does
not grade its own work. An agent-written `{result_file}`
(`results/<id>.md`) is left intact, even if the command or verifier
fails. If the agent writes no file, captured non-empty command output
is saved to that path before verification. A separate
`results/receipts/<id>.md` records the outcome and command output.
Existing task IDs and output names are not reused.

## Writing a new adapter

Implement the small interface in `src/dispatchbridge/adapters/__init__.py`:

```python
class MyAdapter(Adapter):
    name = "my-adapter"

    def run(self, task, workspace, agent_config) -> AdapterResult:
        ...
        return AdapterResult(ok=True, summary="what happened")
```

Rules for contributed adapters: standard library only if possible, no
shell string building from task content, respect `task.timeout`, and add
tests. Register the name in `get_adapter()`.
