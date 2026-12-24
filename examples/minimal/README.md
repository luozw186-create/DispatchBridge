# Minimal example

A five-minute, no-API-key tour. All data here is fictional.

```bash
# from the repository root, after `pip install -e .`
cp -r examples/minimal /tmp/dispatchbridge-demo
cd /tmp/dispatchbridge-demo
dispatchbridge doctor
dispatchbridge validate inbox/example-1.md --workspace .
dispatchbridge run --dry-run
dispatchbridge run
dispatchbridge status
cat prompts/example-1.prompt.md
cat audit.jsonl
```

The single configured agent (`assistant`) uses the manual adapter, so
`run` writes a ready-to-paste prompt instead of executing anything.
The task is awaiting-result, not done. Paste the prompt into your
assistant, save its returned work in `results/example-1.md`, and
review the result against the task's acceptance criteria. Then:

```bash
dispatchbridge complete example-1
dispatchbridge status
cat results/example-1.md
cat results/receipts/example-1.md
```

Copy this folder before running so the example stays pristine.
