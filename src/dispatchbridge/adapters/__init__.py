"""Agent adapters. An adapter receives a validated task and runs it."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..schema import Task


@dataclass
class AdapterResult:
    ok: bool
    summary: str
    exit_code: int | None = None
    duration_ms: int | None = None
    output: str = ""


class Adapter:
    name = "base"

    def run(self, task: Task, workspace: Path, agent_config: dict) -> AdapterResult:
        raise NotImplementedError


def get_adapter(name: str) -> Adapter:
    if name == "manual":
        from .manual import ManualAdapter
        return ManualAdapter()
    if name == "command":
        from .command import CommandAdapter
        return CommandAdapter()
    raise ValueError(f"unknown adapter: {name}")
