"""Workspace layout and the task state machine.

States are directories. Claiming a task is an atomic rename within the
same filesystem, so two runners cannot claim the same task: one rename
wins, the other finds the source gone.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from uuid import uuid4

from .schema import parse_task_file, valid_task_id

STATES = ("inbox", "claimed", "running", "awaiting-result", "done", "failed", "needs-approval")

TRANSITIONS = {
    "inbox": {"claimed", "failed", "needs-approval"},
    "claimed": {"running", "failed"},
    "running": {"awaiting-result", "done", "failed"},
    "awaiting-result": {"done", "failed"},
    "needs-approval": {"inbox", "failed"},
    "done": set(),
    "failed": {"inbox"},
}

CONFIG_NAME = "dispatchbridge.json"
DEFAULT_CONFIG = {
    "agents": {
        "assistant": {"adapter": "manual"},
    }
}


class StateError(RuntimeError):
    pass


class Workspace:
    def __init__(self, root: Path | str):
        self.root = Path(root)

    # -- layout ---------------------------------------------------------
    def state_dir(self, state: str) -> Path:
        if state not in STATES:
            raise StateError(f"unknown state: {state}")
        return self.root / state

    @property
    def results_dir(self) -> Path:
        return self.root / "results"

    def output_dir(self, *parts: str, create: bool = False) -> Path:
        """Bridge-owned output directories must not follow symlinks."""
        directory = self.root
        for part in ("results", *parts):
            directory = directory / part
            if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
                raise StateError(f"unsafe output directory: {part}")
            if create:
                directory.mkdir(exist_ok=True)
        return directory

    @property
    def prompts_dir(self) -> Path:
        return self.root / "prompts"

    @property
    def meta_dir(self) -> Path:
        return self.root / ".dispatchbridge"

    @property
    def config_path(self) -> Path:
        return self.root / CONFIG_NAME

    def ensure_layout(self) -> None:
        for state in STATES:
            self.state_dir(state).mkdir(parents=True, exist_ok=True)
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.prompts_dir.mkdir(parents=True, exist_ok=True)
        self.meta_dir.mkdir(parents=True, exist_ok=True)

    def load_config(self) -> dict:
        if not self.config_path.exists():
            return json.loads(json.dumps(DEFAULT_CONFIG))
        return json.loads(self.config_path.read_text(encoding="utf-8"))

    def allowed_assignees(self) -> set[str]:
        return set(self.load_config().get("agents", {}).keys())

    # -- tasks ----------------------------------------------------------
    def list_tasks(self, state: str) -> list[Path]:
        directory = self.state_dir(state)
        if not directory.exists():
            return []
        return sorted(p for p in directory.glob("*.md") if p.is_file())

    def find_task(self, task_id: str) -> tuple[str, Path] | None:
        if not valid_task_id(task_id):
            return None
        for state in STATES:
            candidate = self.state_dir(state) / f"{task_id}.md"
            if candidate.exists() or candidate.is_symlink():
                return state, candidate
        return None

    def move(self, task_path: Path, to_state: str, *, preserve_conflict: bool = False) -> Path:
        from_state = Path(task_path).parent.name
        if to_state not in TRANSITIONS.get(from_state, set()):
            raise StateError(f"illegal transition: {from_state} -> {to_state}")
        destination = self.state_dir(to_state) / Path(task_path).name
        if destination.exists() or destination.is_symlink():
            if preserve_conflict and to_state == "failed":
                # A rejected duplicate must never replace a previous failure.
                while destination.exists() or destination.is_symlink():
                    destination = self.state_dir("failed") / f"rejected-{uuid4().hex}.md"
            else:
                raise StateError(f"destination already exists: {destination.name} in {to_state}")
        os.rename(task_path, destination)  # atomic on the same filesystem
        return destination

    def known_hashes(self, exclude: Path | None = None) -> dict[str, str]:
        """Map content hash -> task id for every task already in the workspace."""
        hashes: dict[str, str] = {}
        for state in STATES:
            for path in self.list_tasks(state):
                if path.is_symlink() or (exclude is not None and path == exclude):
                    continue
                try:
                    task = parse_task_file(path)
                except Exception:
                    continue
                # Invalid filenames cannot poison a valid task in the inbox.
                if task.id == path.stem:
                    hashes.setdefault(task.content_hash, task.id)
        return hashes

    # -- human approvals (out-of-band, keyed by content hash) -----------
    @property
    def approvals_path(self) -> Path:
        return self.meta_dir / "approvals.json"

    def approved_hashes(self) -> set[str]:
        if not self.approvals_path.exists():
            return set()
        try:
            data = json.loads(self.approvals_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return set()
        return set(data.get("approved_hashes", []))

    def record_approval(self, content_hash: str) -> None:
        self.meta_dir.mkdir(parents=True, exist_ok=True)
        hashes = self.approved_hashes()
        hashes.add(content_hash)
        self.approvals_path.write_text(
            json.dumps({"approved_hashes": sorted(hashes)}, indent=2) + "\n",
            encoding="utf-8")
