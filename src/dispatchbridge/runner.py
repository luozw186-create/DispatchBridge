"""Run inbox tasks through guard, state machine and adapters."""

from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .adapters import get_adapter
from .adapters.command import build_argv
from .audit import append_audit
from .guard import validate_task
from .schema import TaskParseError, parse_task_file
from .state import Workspace


@dataclass
class Outcome:
    task_id: str
    status: str  # done | failed | needs-approval | invalid | duplicate | dry-run
    detail: str = ""


def _write_result(ws: Workspace, task_id: str, status: str, detail: str,
                  output: str = "") -> Path:
    ws.results_dir.mkdir(parents=True, exist_ok=True)
    path = ws.results_dir / f"{task_id}.md"
    text = f"# Result {task_id}\n\nStatus: {status}\n\n{detail}\n"
    if output.strip():
        text += f"\n## Output\n\n```\n{output.strip()}\n```\n"
    path.write_text(text, encoding="utf-8")
    return path


def _verify(ws: Workspace, task, agent_config: dict) -> tuple[bool, str]:
    """Optional owner-configured verify command; the agent does not grade itself."""
    template = agent_config.get("verify_argv")
    if not template:
        return True, ""
    try:
        argv = build_argv(template, task, ws.root)
        proc = subprocess.run(argv, shell=False, cwd=str(ws.root),
                              capture_output=True, text=True, timeout=task.timeout)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        return False, f"verify could not run: {exc}"
    if proc.returncode != 0:
        return False, f"verify command exited with code {proc.returncode}"
    return True, "verify passed"


def run_workspace(ws: Workspace, dry_run: bool = False,
                  only_task: str | None = None) -> list[Outcome]:
    config = ws.load_config()
    agents = config.get("agents", {})
    outcomes: list[Outcome] = []

    for task_path in ws.list_tasks("inbox"):
        if only_task and task_path.stem != only_task:
            continue
        try:
            task = parse_task_file(task_path)
        except (TaskParseError, OSError) as exc:
            outcomes.append(Outcome(task_path.stem, "invalid", str(exc)))
            if not dry_run:
                ws.move(task_path, "failed")
                _write_result(ws, task_path.stem, "failed", f"parse error: {exc}")
                append_audit(ws.root, "invalid", task_path.stem, str(exc))
            continue

        guard = validate_task(task, allowed_assignees=set(agents),
                              approved_hashes=ws.approved_hashes())
        if not guard.valid:
            detail = "; ".join(guard.errors)
            outcomes.append(Outcome(task.id or task_path.stem, "invalid", detail))
            if not dry_run:
                ws.move(task_path, "failed")
                _write_result(ws, task.id or task_path.stem, "failed", detail)
                append_audit(ws.root, "invalid", task.id, detail)
            continue

        duplicates = ws.known_hashes(exclude=task_path)
        if task.content_hash in duplicates:
            detail = f"duplicate of task {duplicates[task.content_hash]} (same content hash)"
            outcomes.append(Outcome(task.id, "duplicate", detail))
            if not dry_run:
                ws.move(task_path, "failed")
                _write_result(ws, task.id, "failed", detail)
                append_audit(ws.root, "duplicate", task.id, detail)
            continue

        if guard.needs_approval:
            detail = "; ".join(guard.approval_reasons)
            outcomes.append(Outcome(task.id, "needs-approval", detail))
            if not dry_run:
                ws.move(task_path, "needs-approval")
                append_audit(ws.root, "needs-approval", task.id, detail)
            continue

        agent_config = agents.get(task.assignee, {})
        if dry_run:
            outcomes.append(Outcome(
                task.id, "dry-run",
                f"would claim and run via adapter '{agent_config.get('adapter', 'manual')}'"))
            continue

        claimed = ws.move(task_path, "claimed")
        append_audit(ws.root, "claimed", task.id, f"assignee={task.assignee}")
        running = ws.move(claimed, "running")
        append_audit(ws.root, "running", task.id)
        start = time.monotonic()
        try:
            adapter = get_adapter(agent_config.get("adapter", "manual"))
            result = adapter.run(task, ws.root, agent_config)
        except Exception as exc:  # adapter bugs must not strand the task
            from .adapters import AdapterResult
            result = AdapterResult(ok=False, summary=f"adapter error: {exc}")

        ok, detail = result.ok, result.summary
        if ok:
            verified, verify_detail = _verify(ws, task, agent_config)
            if not verified:
                ok, detail = False, verify_detail
            elif verify_detail:
                detail = f"{detail}; {verify_detail}"

        final_state = "done" if ok else "failed"
        _write_result(ws, task.id, final_state, detail, result.output)
        ws.move(running, final_state)
        append_audit(ws.root, final_state, task.id, detail,
                     exit_code=result.exit_code,
                     duration_ms=result.duration_ms
                     or int((time.monotonic() - start) * 1000))
        outcomes.append(Outcome(task.id, final_state, detail))

    return outcomes
