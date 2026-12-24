"""Append-only JSONL audit log. Never records environment or secrets."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def append_audit(workspace: Path, event: str, task_id: str = "",
                 detail: str = "", exit_code: int | None = None,
                 duration_ms: int | None = None) -> None:
    record = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "event": event,
        "task_id": task_id,
        "detail": detail,
    }
    if exit_code is not None:
        record["exit_code"] = exit_code
    if duration_ms is not None:
        record["duration_ms"] = duration_ms
    log_path = Path(workspace) / "audit.jsonl"
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
