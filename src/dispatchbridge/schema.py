"""Task file format: Markdown with a small YAML-subset frontmatter block.

Only the standard library is used, so frontmatter parsing intentionally
supports a flat subset: ``key: value`` lines, inline lists ``[a, b]`` and
quoted strings. Nested mappings are not part of the task format.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

REQUIRED_FIELDS = ("id", "assignee", "title", "acceptance", "created_by")
ACTIONS = ("research", "write", "code", "review", "other",
           "delete", "send", "payment", "system")
DANGEROUS_ACTIONS = frozenset({"delete", "send", "payment", "system"})
APPROVAL_VALUES = ("auto", "required")
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def valid_task_id(value: str) -> bool:
    return bool(ID_PATTERN.fullmatch(value)) and ".." not in value


DEFAULT_TIMEOUT = 600
MAX_TIMEOUT = 86400


class TaskParseError(ValueError):
    """Raised when a task file cannot be parsed at all."""


@dataclass
class Task:
    id: str = ""
    assignee: str = ""
    title: str = ""
    acceptance: str = ""
    approval: str = "auto"
    timeout: int = DEFAULT_TIMEOUT
    created_by: str = ""
    action: str = "other"
    attachments: list[str] = field(default_factory=list)
    body: str = ""
    extra: dict[str, str] = field(default_factory=dict)
    raw: str = ""

    @property
    def content_hash(self) -> str:
        normalized = "\n".join(line.rstrip() for line in self.raw.strip().splitlines())
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _parse_value(value: str):
    value = value.strip()
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [item.strip().strip("'\"") for item in inner.split(",") if item.strip()]
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def parse_task_text(text: str) -> Task:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise TaskParseError("task file must start with a '---' frontmatter block")
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        raise TaskParseError("frontmatter block is not closed with '---'")

    fields: dict[str, object] = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            raise TaskParseError(f"invalid frontmatter line: {line!r}")
        key, _, value = line.partition(":")
        fields[key.strip()] = _parse_value(value)

    body = "\n".join(lines[end + 1:]).strip("\n")
    known = {"id", "assignee", "title", "acceptance", "approval", "timeout",
             "created_by", "action", "attachments"}
    attachments = fields.get("attachments", [])
    if isinstance(attachments, str):
        attachments = [a.strip() for a in attachments.split(",") if a.strip()]

    timeout_raw = fields.get("timeout", DEFAULT_TIMEOUT)
    try:
        timeout = int(str(timeout_raw))
    except ValueError:
        timeout = -1  # guard reports this as an invalid field

    return Task(
        id=str(fields.get("id", "")),
        assignee=str(fields.get("assignee", "")),
        title=str(fields.get("title", "")),
        acceptance=str(fields.get("acceptance", "")),
        approval=str(fields.get("approval", "auto")),
        timeout=timeout,
        created_by=str(fields.get("created_by", "")),
        action=str(fields.get("action", "other")),
        attachments=list(attachments),
        body=body,
        extra={k: str(v) for k, v in fields.items() if k not in known},
        raw=text,
    )


def parse_task_file(path: Path) -> Task:
    return parse_task_text(Path(path).read_text(encoding="utf-8"))


def render_task(task: Task) -> str:
    lines = [
        "---",
        f"id: {task.id}",
        f"assignee: {task.assignee}",
        f"title: {task.title}",
        f"acceptance: {task.acceptance}",
        f"approval: {task.approval}",
        f"timeout: {task.timeout}",
        f"created_by: {task.created_by}",
        f"action: {task.action}",
    ]
    if task.attachments:
        lines.append("attachments: [" + ", ".join(task.attachments) + "]")
    lines += ["---", "", task.body.strip(), ""]
    return "\n".join(lines)
