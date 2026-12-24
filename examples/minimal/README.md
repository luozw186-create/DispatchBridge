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
cat results/example-1.md
cat audit.jsonl
```

The single configured agent (`assistant`) uses the manual adapter, so
`run` writes a ready-to-paste prompt instead of executing anything.
Copy this folder before running so the example stays pristine.
