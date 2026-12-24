"""Run inbox tasks through guard, state machine and adapters."""

from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from .adapters import AdapterResult, get_adapter
from .adapters.command import build_argv
from .audit import append_audit
from .guard import validate_task
from .schema import TaskParseError, parse_task_file, valid_task_id
from .state import STATES, StateError, Workspace


@dataclass
class Outcome:
    task_id: str
    status: str  # done | failed | awaiting-result | needs-approval | invalid | duplicate | dry-run
    detail: str = ""


def _occupied(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def _write_receipt(ws: Workspace, task_id: str, status: str, detail: str,
                   output: str = "", *, rejected: bool = False) -> Path:
    """Receipts never share an artifact path or overwrite an earlier receipt."""
    if rejected:
        # Untrusted identifiers belong in the receipt body, never its path.
        directory = ws.output_dir("receipts", "rejected", create=True)
        path = directory / f"{uuid4().hex}.md"
    else:
        if not valid_task_id(task_id):
            raise StateError("cannot write a receipt for an invalid task id")
        directory = ws.output_dir("receipts", create=True)
        path = directory / f"{task_id}.md"
    text = f"# Receipt {task_id}\n\nStatus: {status}\n\n{detail}\n"
    if output.strip():
        text += "\n## Command output\n\n    " + "\n    ".join(output.strip().splitlines()) + "\n"
    with path.open("x", encoding="utf-8") as receipt:
        receipt.write(text)
    return path


def _reject(ws: Workspace, path: Path, status: str, detail: str) -> None:
    receipt = _write_receipt(ws, path.stem, status, detail, rejected=True)
    moved = ws.move(path, "failed", preserve_conflict=True)
    append_audit(ws.root, status, path.stem,
                 f"{detail}; receipt={receipt.relative_to(ws.root)}; failed/{moved.name}")


def _verify(ws: Workspace, task, agent_config: dict,
            task_path: Path) -> tuple[bool, str]:
    """Optional owner-configured verify command; the agent does not grade itself."""
    template = agent_config.get("verify_argv")
    if not template:
        return True, ""
    try:
        argv = build_argv(template, task, ws.root, task_path=task_path)
        proc = subprocess.run(argv, shell=False, cwd=str(ws.root),
                              capture_output=True, text=True, timeout=task.timeout)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        return False, f"verify could not run: {exc}"
    if proc.returncode != 0:
        return False, f"verify command exited with code {proc.returncode}"
    return True, "verify passed"


def _artifact(ws: Workspace, task_id: str) -> Path:
    path = ws.output_dir() / f"{task_id}.md"
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise StateError("unsafe result artifact")
    return path


def _finish(ws: Workspace, running: Path, task_id: str, status: str,
            detail: str, output: str = "", *, exit_code: int | None = None,
            duration_ms: int | None = None) -> Outcome:
    _write_receipt(ws, task_id, status, detail, output)
    ws.move(running, status)
    append_audit(ws.root, status, task_id, detail,
                 exit_code=exit_code, duration_ms=duration_ms)
    return Outcome(task_id, status, detail)


def complete_manual(ws: Workspace, task_id: str) -> Outcome:
    """The human accepts a returned artifact; a configured verifier must also pass."""
    if not valid_task_id(task_id):
        return Outcome(task_id, "invalid", "invalid task id")
    path = ws.state_dir("awaiting-result") / f"{task_id}.md"
    if not path.is_file() or path.is_symlink():
        return Outcome(task_id, "invalid", "task is not awaiting a result")
    try:
        task = parse_task_file(path)
        agents = ws.load_config().get("agents", {})
        guard = validate_task(task, allowed_assignees=set(agents),
                              approved_hashes=ws.approved_hashes(), expected_id=task_id)
        if not guard.runnable:
            return Outcome(task_id, "invalid", "; ".join(guard.errors + guard.approval_reasons))
        artifact = _artifact(ws, task_id)
        if not artifact.is_file() or not artifact.read_text(encoding="utf-8").strip():
            return Outcome(task_id, "awaiting-result", "return a non-empty results/<id>.md first")
        if _occupied(ws.output_dir("receipts") / f"{task_id}.md"):
            return Outcome(task_id, "invalid", "a final receipt already exists; nothing changed")
    except (OSError, ValueError, StateError) as exc:
        return Outcome(task_id, "invalid", str(exc))

    verified, detail = _verify(ws, task, agents[task.assignee], path)
    if not verified:
        append_audit(ws.root, "verification-failed", task_id, detail)
        return Outcome(task_id, "awaiting-result", detail)
    return _finish(ws, path, task_id, "done",
                   "human accepted returned artifact" + (f"; {detail}" if detail else ""))


def run_workspace(ws: Workspace, dry_run: bool = False,
                  only_task: str | None = None) -> list[Outcome]:
    config = ws.load_config()
    agents = config.get("agents", {})
    outcomes: list[Outcome] = []
    # Fail closed rather than follow a symlink in bridge-owned output paths.
    ws.output_dir("receipts", "rejected")

    for task_path in ws.list_tasks("inbox"):
        if only_task and task_path.stem != only_task:
            continue
        try:
            if task_path.is_symlink():
                raise TaskParseError("task file must not be a symlink")
            task = parse_task_file(task_path)
        except (TaskParseError, OSError, UnicodeError) as exc:
            outcomes.append(Outcome(task_path.stem, "invalid", str(exc)))
            if not dry_run:
                _reject(ws, task_path, "invalid", f"parse error: {exc}")
            continue

        guard = validate_task(task, allowed_assignees=set(agents),
                              approved_hashes=ws.approved_hashes(),
                              expected_id=task_path.stem)
        if not guard.valid:
            detail = "; ".join(guard.errors)
            outcomes.append(Outcome(task_path.stem, "invalid", detail))
            if not dry_run:
                _reject(ws, task_path, "invalid", detail)
            continue

        duplicates = ws.known_hashes(exclude=task_path)
        same_id = any(
            _occupied(ws.state_dir(state) / task_path.name)
            for state in STATES if state != "inbox"
        )
        existing_output = (_occupied(ws.results_dir / f"{task.id}.md")
                           or _occupied(ws.output_dir("receipts") / f"{task.id}.md"))
        if task.content_hash in duplicates or same_id or existing_output:
            detail = "task id, content, or output already exists; original preserved"
            outcomes.append(Outcome(task.id, "duplicate", detail))
            if not dry_run:
                _reject(ws, task_path, "duplicate", detail)
            continue

        if guard.needs_approval:
            detail = "; ".join(guard.approval_reasons)
            outcomes.append(Outcome(task.id, "needs-approval", detail))
            if not dry_run:
                ws.move(task_path, "needs-approval")
                append_audit(ws.root, "needs-approval", task.id, detail)
            continue

        agent_config = agents.get(task.assignee, {})
        adapter_name = agent_config.get("adapter", "manual")
        if dry_run:
            outcomes.append(Outcome(
                task.id, "dry-run", f"would claim and run via adapter '{adapter_name}'"))
            continue

        claimed = ws.move(task_path, "claimed")
        append_audit(ws.root, "claimed", task.id, f"assignee={task.assignee}")
        running = ws.move(claimed, "running")
        append_audit(ws.root, "running", task.id)
        start = time.monotonic()
        try:
            adapter = get_adapter(adapter_name)
            result = adapter.run(task, ws.root, agent_config)
        except Exception as exc:  # adapter bugs must not strand the task
            result = AdapterResult(ok=False, summary=f"adapter error: {exc}")

        ok, detail = result.ok, result.summary
        if ok and adapter_name == "manual":
            ws.move(running, "awaiting-result")
            append_audit(ws.root, "awaiting-result", task.id, detail)
            outcomes.append(Outcome(task.id, "awaiting-result", detail))
            continue

        # An explicit CLI artifact takes precedence over captured stdout/stderr.
        # If no file was produced, preserve textual output before verification.
        if adapter_name == "command":
            try:
                artifact = _artifact(ws, task.id)
                if result.output.strip() and not _occupied(artifact):
                    with artifact.open("x", encoding="utf-8") as fh:
                        fh.write(result.output)
            except (OSError, StateError) as exc:
                ok, detail = False, f"result artifact could not be preserved: {exc}"

        if ok:
            verified, verify_detail = _verify(ws, task, agent_config, running)
            if not verified:
                ok, detail = False, verify_detail
            elif verify_detail:
                detail = f"{detail}; {verify_detail}"

        final_state = "done" if ok else "failed"
        outcomes.append(_finish(
            ws, running, task.id, final_state, detail, result.output,
            exit_code=result.exit_code,
            duration_ms=result.duration_ms or int((time.monotonic() - start) * 1000)))

    return outcomes
