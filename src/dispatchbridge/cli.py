"""Command line interface: init / new / validate / run / status / doctor / approve / complete."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .audit import append_audit
from .guard import validate_task
from .runner import complete_manual, run_workspace
from .schema import Task, TaskParseError, parse_task_file, render_task
from .state import STATES, StateError, Workspace


def _ws(args) -> Workspace:
    return Workspace(Path(args.workspace))


def cmd_init(args) -> int:
    ws = Workspace(Path(args.path))
    ws.ensure_layout()
    if not ws.config_path.exists():
        ws.config_path.write_text(
            json.dumps({"agents": {"assistant": {"adapter": "manual"}}}, indent=2) + "\n",
            encoding="utf-8")
    print(f"initialized workspace at {ws.root}")
    print("states: " + ", ".join(STATES))
    return 0


def cmd_new(args) -> int:
    ws = _ws(args)
    ws.ensure_layout()
    task = Task(id=args.id, assignee=args.assignee, title=args.title,
                acceptance=args.acceptance, approval=args.approval,
                timeout=args.timeout, created_by=args.created_by,
                action=args.action, body=args.body)
    guard = validate_task(task, allowed_assignees=ws.allowed_assignees())
    if not guard.valid:
        for error in guard.errors:
            print(f"error: {error}", file=sys.stderr)
        return 1
    destination = ws.state_dir("inbox") / f"{task.id}.md"
    if destination.exists() or ws.find_task(task.id):
        print(f"error: task {task.id} already exists", file=sys.stderr)
        return 1
    destination.write_text(render_task(task), encoding="utf-8")
    append_audit(ws.root, "created", task.id, f"assignee={task.assignee}")
    print(f"created inbox/{task.id}.md")
    if guard.needs_approval:
        print("note: this task will need human approval before it runs")
    return 0


def cmd_validate(args) -> int:
    path = Path(args.file)
    try:
        task = parse_task_file(path)
    except (TaskParseError, OSError, UnicodeError) as exc:
        print(f"invalid: {exc}")
        return 1
    allowed = None
    approved: set[str] = set()
    if args.workspace:
        ws = _ws(args)
        allowed = ws.allowed_assignees()
        approved = ws.approved_hashes()
    guard = validate_task(task, allowed_assignees=allowed, approved_hashes=approved,
                          expected_id=path.stem)
    if not guard.valid:
        for error in guard.errors:
            print(f"invalid: {error}")
        return 1
    if guard.needs_approval:
        for reason in guard.approval_reasons:
            print(f"needs-approval: {reason}")
        return 3
    print(f"valid: {task.id} (assignee={task.assignee}, action={task.action})")
    return 0


def cmd_run(args) -> int:
    ws = _ws(args)
    try:
        ws.ensure_layout()
        outcomes = run_workspace(ws, dry_run=args.dry_run, only_task=args.task)
    except (OSError, StateError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if not outcomes:
        print("inbox is empty; nothing to run")
        return 0
    exit_code = 0
    for outcome in outcomes:
        print(f"{outcome.task_id}: {outcome.status}"
              + (f" — {outcome.detail}" if outcome.detail else ""))
        if outcome.status in ("failed", "invalid", "duplicate"):
            exit_code = 1
    return exit_code


def cmd_complete(args) -> int:
    try:
        outcome = complete_manual(_ws(args), args.task_id)
    except (OSError, StateError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"{outcome.task_id}: {outcome.status} — {outcome.detail}")
    return 0 if outcome.status == "done" else 1


def cmd_status(args) -> int:
    ws = _ws(args)
    for state in STATES:
        tasks = ws.list_tasks(state)
        print(f"{state}: {len(tasks)}"
              + (f" ({', '.join(p.stem for p in tasks)})" if tasks else ""))
    return 0


def cmd_approve(args) -> int:
    """Human approval: record the content hash out-of-band, requeue the task."""
    ws = _ws(args)
    found = ws.find_task(args.task_id)
    if not found:
        print(f"error: task {args.task_id} not found", file=sys.stderr)
        return 1
    state, path = found
    if state != "needs-approval":
        print(f"error: task {args.task_id} is in {state}, not needs-approval",
              file=sys.stderr)
        return 1
    task = parse_task_file(path)
    ws.record_approval(task.content_hash)
    ws.move(path, "inbox")
    append_audit(ws.root, "approved", task.id, "human approval recorded")
    print(f"approved {task.id}; moved back to inbox")
    return 0


def cmd_doctor(args) -> int:
    ws = _ws(args)
    problems: list[str] = []
    print(f"dispatchbridge {__version__} / python {sys.version.split()[0]}")
    print(f"workspace: {ws.root}")
    if not ws.root.exists():
        problems.append("workspace directory does not exist (run init first)")
    for state in STATES:
        if not ws.state_dir(state).exists():
            problems.append(f"missing state directory: {state}")
    try:
        config = ws.load_config()
    except (OSError, json.JSONDecodeError) as exc:
        problems.append(f"config is not valid JSON: {exc}")
        config = {}
    agents = config.get("agents", {})
    if not agents:
        problems.append("no agents configured")
    for name, agent in agents.items():
        adapter = agent.get("adapter", "manual")
        if adapter not in ("manual", "command"):
            problems.append(f"agent '{name}': unknown adapter '{adapter}'")
        if adapter == "command":
            argv = agent.get("argv")
            if not isinstance(argv, list) or not argv \
                    or not all(isinstance(p, str) for p in argv):
                problems.append(f"agent '{name}': command adapter needs argv as a "
                                "non-empty list of strings (never a shell string)")
        verify = agent.get("verify_argv")
        if verify is not None and (not isinstance(verify, list)
                                   or not all(isinstance(p, str) for p in verify)):
            problems.append(f"agent '{name}': verify_argv must be a list of strings")
    if problems:
        for problem in problems:
            print(f"problem: {problem}")
        return 1
    print(f"agents: {', '.join(sorted(agents))}")
    print("doctor: ok")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dispatchbridge",
        description="File-based dispatch bridge for multiple AI assistants.")
    parser.add_argument("--version", action="version",
                        version=f"dispatchbridge {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="create a workspace")
    p.add_argument("path")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("new", help="create a task in the inbox")
    p.add_argument("--workspace", default=".")
    p.add_argument("--id", required=True)
    p.add_argument("--assignee", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--acceptance", required=True)
    p.add_argument("--action", default="other")
    p.add_argument("--approval", default="auto", choices=["auto", "required"])
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--created-by", default="human")
    p.add_argument("--body", default="Describe the work here.")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("validate", help="validate a task file (exit 3 = needs approval)")
    p.add_argument("file")
    p.add_argument("--workspace", default=None)
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("run", help="process inbox tasks")
    p.add_argument("--workspace", default=".")
    p.add_argument("--task", default=None, help="only run this task id")
    p.add_argument("--dry-run", action="store_true",
                   help="report what would happen; change nothing")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("status", help="show task counts per state")
    p.add_argument("--workspace", default=".")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("approve", help="human-approve a needs-approval task")
    p.add_argument("--workspace", default=".")
    p.add_argument("task_id")
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("complete", help="human-accept a returned manual result after verification")
    p.add_argument("--workspace", default=".")
    p.add_argument("task_id")
    p.set_defaults(func=cmd_complete)

    p = sub.add_parser("doctor", help="check workspace and config")
    p.add_argument("--workspace", default=".")
    p.set_defaults(func=cmd_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
