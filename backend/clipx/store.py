"""Tiny JSON-file project store (swap for Postgres when you outgrow it)."""
from __future__ import annotations
import json
import re
import threading
import uuid
from pathlib import Path

from .config import DATA_DIR, project_dir

_lock = threading.RLock()
_ID = re.compile(r"^[0-9a-f]{12}$")


def valid_id(pid: str) -> bool:
    return bool(_ID.match(pid))


def _path(pid: str) -> Path:
    if not valid_id(pid):
        raise KeyError(pid)
    return project_dir(pid) / "project.json"


def create(**fields) -> dict:
    pid = uuid.uuid4().hex[:12]
    proj = {"id": pid, "status": "queued", "progress": 0.0, "stage": "Queued", "error": None,
            "title": "Untitled", "duration": 0, "clips": [], **fields}
    save(proj)
    return proj


def save(proj: dict) -> None:
    with _lock:
        p = _path(proj["id"])
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(proj, indent=2))
        tmp.replace(p)


def load(pid: str) -> dict:
    with _lock:
        p = _path(pid)
        if not p.exists():
            raise KeyError(pid)
        return json.loads(p.read_text())


def update(pid: str, **fields) -> dict:
    with _lock:
        proj = load(pid)
        proj.update(fields)
        save(proj)
        return proj


def list_all() -> list[dict]:
    root = DATA_DIR / "projects"
    if not root.exists():
        return []
    out = []
    for d in root.iterdir():
        f = d / "project.json"
        if f.exists():
            try:
                out.append(json.loads(f.read_text()))
            except json.JSONDecodeError:
                pass
    return sorted(out, key=lambda p: p.get("created", 0), reverse=True)
