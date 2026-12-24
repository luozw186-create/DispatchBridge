import json
import tempfile
from pathlib import Path

from dispatchbridge.schema import Task, render_task
from dispatchbridge.state import Workspace


def make_workspace(agents=None) -> tuple[tempfile.TemporaryDirectory, Workspace]:
    tmp = tempfile.TemporaryDirectory()
    ws = Workspace(Path(tmp.name) / "ws")
    ws.ensure_layout()
    config = {"agents": agents or {"assistant": {"adapter": "manual"}}}
    ws.config_path.write_text(json.dumps(config), encoding="utf-8")
    return tmp, ws


def make_task(**overrides) -> Task:
    fields = dict(
        id="task-1", assignee="assistant", title="Summarize the notes",
        acceptance="A summary exists", approval="auto", timeout=60,
        created_by="human", action="research",
        body="Summarize the fictional meeting notes.",
    )
    fields.update(overrides)
    return Task(**fields)


def drop_task(ws: Workspace, task: Task, state: str = "inbox") -> Path:
    path = ws.state_dir(state) / f"{task.id}.md"
    path.write_text(render_task(task), encoding="utf-8")
    return path


def snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file()}
