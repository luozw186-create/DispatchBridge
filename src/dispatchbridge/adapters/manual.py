"""Manual handoff adapter for desktop-app AI assistants.

Some assistants have no CLI: a human pastes the prompt into the app.
This adapter writes a ready-to-paste prompt file and reports the task
as handed off, instead of pretending the work is done.
"""

from __future__ import annotations

import time
from pathlib import Path

from ..schema import Task
from . import Adapter, AdapterResult


class ManualAdapter(Adapter):
    name = "manual"

    def run(self, task: Task, workspace: Path, agent_config: dict) -> AdapterResult:
        start = time.monotonic()
        prompts_dir = Path(workspace) / "prompts"
        prompts_dir.mkdir(parents=True, exist_ok=True)
        prompt_path = prompts_dir / f"{task.id}.prompt.md"
        prompt_path.write_text(
            f"# Task {task.id}: {task.title}\n\n"
            f"Assignee: {task.assignee}\n\n"
            f"## Instructions\n\n{task.body.strip()}\n\n"
            f"## Acceptance criteria\n\n{task.acceptance}\n\n"
            "When finished, report what you did and how it meets the "
            "acceptance criteria.\n",
            encoding="utf-8",
        )
        return AdapterResult(
            ok=True,
            summary=f"prompt written to prompts/{prompt_path.name}; "
                    "paste it into the assigned assistant app",
            duration_ms=int((time.monotonic() - start) * 1000),
        )
