# Security Policy

## Reporting

Please report vulnerabilities privately via GitHub's private vulnerability
reporting for this repository (Security tab → Report a vulnerability).
Do not open a public issue for a security problem.

## Threat model in one paragraph

DispatchBridge triggers AI agents on your own machine. A task file is
therefore an instruction to do real work: only run task files you wrote or
reviewed, the same way you would only run scripts you trust. The guard
reduces accidents (dangerous action categories wait for human approval,
paths are fenced to the workspace, commands are owner-configured argv
arrays with no shell), but it cannot make an untrusted task safe — the
assigned agent itself may have broad access to your files and tools.

## Built-in protections

- Dangerous actions (delete / send / payment / system) require out-of-band
  human approval recorded against the task's content hash; a task file
  cannot approve itself.
- Assignee allowlist from the workspace config.
- Attachments and output paths must be workspace-relative; absolute paths,
  `~`, and `..` traversal are rejected.
- Command adapters use argv arrays with `shell=False`; task content is
  substituted into single argv elements, never concatenated into a shell
  string.
- Audit log records events, exit codes, and durations — never environment
  variables or credentials.
- No telemetry, no network requests of its own, no credential storage.

## Your responsibilities

- Review needs-approval tasks before approving them.
- Configure command adapters with the least privilege the agent supports.
- Check result files before sharing them; agents may quote your data back.
