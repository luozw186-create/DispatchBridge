"""Guard rules: field validation, assignee allowlist, path fence, approvals.

The guard never executes anything. It classifies a task as invalid,
valid-but-needs-approval, or valid-and-runnable. Dangerous actions
(delete / send / payment / system) always need approval unless a human
has recorded an out-of-band approval for this exact task content hash;
a task file cannot approve itself by declaring a field.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath, PureWindowsPath

from .schema import (ACTIONS, APPROVAL_VALUES, DANGEROUS_ACTIONS, ID_PATTERN,
                     MAX_TIMEOUT, REQUIRED_FIELDS, Task)


@dataclass
class GuardResult:
    errors: list[str] = field(default_factory=list)
    approval_reasons: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.errors

    @property
    def needs_approval(self) -> bool:
        return bool(self.approval_reasons)

    @property
    def runnable(self) -> bool:
        return self.valid and not self.needs_approval


def check_relative_path(value: str) -> str | None:
    """Return an error string if *value* escapes the workspace, else None."""
    if not value or not value.strip():
        return "empty path"
    if value.startswith("~"):
        return f"path must be workspace-relative, got: {value}"
    if PurePosixPath(value).is_absolute() or PureWindowsPath(value).is_absolute():
        return f"absolute paths are not allowed: {value}"
    if re.match(r"^[A-Za-z]:", value):
        return f"absolute paths are not allowed: {value}"
    parts = re.split(r"[/\\]", value)
    if ".." in parts:
        return f"path traversal ('..') is not allowed: {value}"
    return None


def validate_task(task: Task,
                  allowed_assignees: set[str] | None = None,
                  approved_hashes: set[str] | None = None,
                  expected_id: str | None = None) -> GuardResult:
    result = GuardResult()
    approved_hashes = approved_hashes or set()

    for name in REQUIRED_FIELDS:
        if not str(getattr(task, name, "")).strip():
            result.errors.append(f"missing required field: {name}")

    if task.id and not ID_PATTERN.fullmatch(task.id):
        result.errors.append(
            "id must match [A-Za-z0-9][A-Za-z0-9._-]{0,63} and contain no path separators")
    if ".." in task.id:
        result.errors.append("id must not contain '..'")
    if expected_id is not None and task.id != expected_id:
        result.errors.append("task id must match the file name")

    if allowed_assignees is not None and task.assignee \
            and task.assignee not in allowed_assignees:
        result.errors.append(
            f"assignee '{task.assignee}' is not in the allowlist "
            f"({', '.join(sorted(allowed_assignees)) or 'empty'})")

    if task.action not in ACTIONS:
        result.errors.append(
            f"action '{task.action}' is not one of: {', '.join(ACTIONS)}")

    if task.approval not in APPROVAL_VALUES:
        result.errors.append(
            f"approval '{task.approval}' is not one of: {', '.join(APPROVAL_VALUES)} "
            "(a task file cannot approve itself)")

    if not isinstance(task.timeout, int) or task.timeout <= 0 or task.timeout > MAX_TIMEOUT:
        result.errors.append(f"timeout must be an integer in 1..{MAX_TIMEOUT} seconds")

    for attachment in task.attachments:
        problem = check_relative_path(attachment)
        if problem:
            result.errors.append(problem)
    output_path = task.extra.get("output_path")
    if output_path:
        problem = check_relative_path(output_path)
        if problem:
            result.errors.append(problem)

    if not task.body.strip():
        result.errors.append("task body (instructions) is empty")

    human_approved = task.content_hash in approved_hashes
    if not human_approved:
        if task.action in DANGEROUS_ACTIONS:
            result.approval_reasons.append(
                f"action '{task.action}' is dangerous and needs human approval")
        if task.approval == "required":
            result.approval_reasons.append("task declares approval: required")

    return result
