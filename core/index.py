"""A small codebase index: files, line counts, symbols and imports.

It is plain JSON in memory/code_index.json (gitignored). Built with regexes,
so it works for every language and needs no extra package.
"""
import json
import os
import re
from datetime import datetime

from core import BASE_DIR, log_error
from tools import ToolError, get_root, read_text, safe_path, walk_files

INDEX_FILE = os.path.join(BASE_DIR, "memory", "code_index.json")
SYMBOL_RE = re.compile(
    r"^\s*(?:async\s+)?def\s+(\w+)|^\s*class\s+(\w+)", re.M)
IMPORT_RE = re.compile(
    r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", re.M)
MAX_FILE_BYTES = 1_000_000


def load():
    try:
        with open(INDEX_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception as error:
        log_error("read code index", error)
        return {}


def build(root=None):
    """Scan the workspace and save the index. Returns the index data."""
    root = os.path.realpath(root or get_root())
    files = {}
    for rel in walk_files():
        try:
            full = safe_path(rel)
            if os.path.getsize(full) > MAX_FILE_BYTES:
                continue
            text = read_text(full)
        except (ToolError, OSError):
            continue
        symbols = []
        for match in SYMBOL_RE.finditer(text):
            kind = "def" if match.group(1) else "class"
            symbols.append(f"{kind} {match.group(1) or match.group(2)}")
        imports = []
        for match in IMPORT_RE.finditer(text):
            name = match.group(1) or match.group(2)
            if name and name not in imports:
                imports.append(name)
        files[rel] = {"lines": len(text.splitlines()),
                      "size": len(text.encode("utf-8")),
                      "symbols": symbols, "imports": imports}
    data = {"root": root,
            "built_at": datetime.now().isoformat(timespec="seconds"),
            "files": files}
    try:
        os.makedirs(os.path.dirname(INDEX_FILE), exist_ok=True)
        with open(INDEX_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
    except Exception as error:
        log_error("save code index", error)
    return data


def search(query, limit=20):
    """Find a word in file paths, symbols and imports."""
    query = str(query or "").strip().lower()
    if not query:
        return []
    data = load() or build()
    hits = []
    for rel, info in (data.get("files") or {}).items():
        if query in rel.lower():
            hits.append((rel, "(file name)"))
        for symbol in info.get("symbols", []):
            if query in symbol.lower():
                hits.append((rel, symbol))
        for imported in info.get("imports", []):
            if query in imported.lower():
                hits.append((rel, "import " + imported))
        if len(hits) >= limit:
            break
    return hits[:limit]


def stats():
    data = load()
    files = data.get("files") or {}
    if not files:
        return "No index yet. Run /index build."
    lines = sum(int(info.get("lines", 0)) for info in files.values())
    symbols = sum(len(info.get("symbols", [])) for info in files.values())
    return (f"{len(files)} files | {lines} lines | {symbols} symbols | "
            f"built {data.get('built_at', '?')}")


__all__ = ["INDEX_FILE", "build", "load", "search", "stats"]
