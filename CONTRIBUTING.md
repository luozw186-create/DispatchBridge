# Contributing

Thanks for helping DispatchBridge grow. Small, real improvements beat big
speculative ones.

## Ground rules

- Standard library only at runtime. New dependencies need a strong case.
- Safety defaults are features: guard rules, approval gate, argv-only
  commands, path fence, and dry-run must not get weaker.
- Never include real personal data in issues, tests, or examples. Use
  fictional names, paths, and data.
- Every behavior change comes with a test.

## Development

```bash
git clone <this-repo> && cd dispatchbridge
PYTHONPATH=src:. python3 -m unittest discover -s tests -v
```

## Pull requests

1. One change per PR; describe the problem and the fix.
2. Add or update tests; CI must be green.
3. Update CHANGELOG.md under "Unreleased".
4. New adapters are welcome — see docs/adapters.md for the interface and
   keep them dependency-free if you can.

## Issues

Use the issue templates. For adapter requests, name the tool, how it is
invoked (CLI flags / desktop app), and what a task handoff should look like.
