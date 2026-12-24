# Adapters

An adapter receives a validated task and runs it for one configured agent.

## Built-in adapters

### manual

For desktop-app assistants without a CLI. Writes
`prompts/<id>.prompt.md` — title, instructions, acceptance criteria —
ready to paste into the app. The result file records the handoff; it does
not claim the work is done.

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
not grade its own work.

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
