"""File backups for /undo.

Backups live in memory/backups/ next to the other app data, never in the
workspace. Secret files (.env) are never copied.
"""
import json
import os
import re
import shutil
from datetime import datetime

from core import BASE_DIR, log_error

BACKUP_DIR = os.path.join(BASE_DIR, "memory", "backups")
INDEX_FILE = os.path.join(BACKUP_DIR, "index.json")


def _load():
    try:
        with open(INDEX_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except FileNotFoundError:
        return []
    except Exception as error:
        log_error("read backup index", error)
        return []


def _save(entries):
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        with open(INDEX_FILE, "w", encoding="utf-8") as f:
            json.dump(entries, f, indent=2, ensure_ascii=False)
            f.write("\n")
    except Exception as error:
        log_error("save backup index", error)


def backup_file(full_path, workspace, kind="edit"):
    """Copy a file before it changes. Returns the backup name, or None."""
    from tools import is_secret

    full = os.path.realpath(full_path)
    root = os.path.realpath(workspace)
    if is_secret(full) or not os.path.isfile(full):
        return None
    rel = os.path.relpath(full, root)
    if rel == ".." or rel.startswith(".." + os.sep):
        return None

    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", rel).strip("_") or "file"
        name = f"{safe}.{stamp}.bak"
        shutil.copy2(full, os.path.join(BACKUP_DIR, name))
        entries = _load()
        entries.append({
            "path": rel.replace("\\", "/"),
            "name": name,
            "workspace": root,
            "kind": kind,
            "when": datetime.now().isoformat(timespec="seconds"),
        })
        _save(entries[-100:])
        return name
    except Exception as error:
        log_error("backup file", error)
        return None


def undo_last(workspace):
    """Restore the newest backup for this workspace. Returns its path."""
    entries = _load()
    root = os.path.realpath(workspace)

    while entries:
        item = entries.pop()
        if os.path.realpath(str(item.get("workspace", ""))) != root:
            continue
        source = os.path.join(BACKUP_DIR, str(item.get("name", "")))
        rel = str(item.get("path", ""))
        if not os.path.isfile(source) or not rel:
            continue
        try:
            from tools import ToolError, safe_path
            full = safe_path(rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            shutil.copy2(source, full)
            _save(entries)
            return rel
        except (ToolError, OSError) as error:
            log_error("undo file", error)
            _save(entries)
            continue
    _save(entries)
    return None


def undo_many(workspace, count=1):
    """Restore up to count backups. Returns the restored paths, newest first."""
    restored = []
    for _ in range(max(1, int(count))):
        path = undo_last(workspace)
        if not path:
            break
        restored.append(path)
    return restored


__all__ = ["BACKUP_DIR", "INDEX_FILE", "backup_file", "undo_last", "undo_many"]
