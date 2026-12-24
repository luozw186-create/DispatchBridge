"""Generic CLI adapter.

The command is configured by the workspace owner as an argv array.
Task content is never concatenated into a shell string: placeholders
such as {task_file} are substituted inside single argv elements and
the process is started with shell=False.
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from ..schema import Task
from . import Adapter, AdapterResult


def build_argv(template: list, task: Task, workspace: Path,
               task_path: Path | None = None) -> list[str]:
    if not isinstance(template, list) or not template \
            or not all(isinstance(part, str) for part in template):
        raise ValueError("agent 'argv' must be a non-empty list of strings")
    workspace = Path(workspace).resolve()
    values = {
        "{task_id}": task.id,
        "{title}": task.title,
        "{assignee}": task.assignee,
        "{task_file}": str(task_path.resolve() if task_path is not None
                           else workspace / "running" / f"{task.id}.md"),
        "{result_file}": str(Path(workspace) / "results" / f"{task.id}.md"),
        "{workspace}": str(workspace),
    }
    argv = []
    for part in template:
        for placeholder, value in values.items():
            part = part.replace(placeholder, value)
        argv.append(part)
    return argv


class CommandAdapter(Adapter):
    name = "command"

    def run(self, task: Task, workspace: Path, agent_config: dict) -> AdapterResult:
        start = time.monotonic()
        try:
            argv = build_argv(agent_config.get("argv", []), task, Path(workspace))
        except ValueError as exc:
            return AdapterResult(ok=False, summary=str(exc))
        try:
            proc = subprocess.run(
                argv, shell=False, cwd=str(workspace),
                capture_output=True, text=True, timeout=task.timeout)
        except subprocess.TimeoutExpired:
            return AdapterResult(
                ok=False, summary=f"timed out after {task.timeout}s",
                duration_ms=int((time.monotonic() - start) * 1000))
        except OSError as exc:
            return AdapterResult(ok=False, summary=f"could not start command: {exc}")
        output = (proc.stdout or "") + (proc.stderr or "")
        return AdapterResult(
            ok=proc.returncode == 0,
            summary=f"command exited with code {proc.returncode}",
            exit_code=proc.returncode,
            duration_ms=int((time.monotonic() - start) * 1000),
            output=output[-8000:],
        )
