"""Lightweight code quality tools: structure, lint and whitespace format.

No external packages are required, so these work offline and never crash
when linters like ruff are not installed.
"""
import ast
import os
import re

from tools import (ToolError, ensure_newline, get_root, is_secret, read_text,
                   safe_path, walk_files)
from tools.edit_file import edit_file

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv",
             ".idea", ".vscode", "dist", "build", ".pytest_cache",
             ".ruff_cache", ".mypy_cache"}
MAX_FILES = 60
MAX_LINES = 120
MAX_LINE_LEN = 100
SYMBOL_RE = re.compile(
    r"^\s*(?:async\s+)?(?:def|function|class|interface)\s+(\w+)")
HEADING_RE = re.compile(r"^\s{0,3}#{1,3}\s+(.+?)\s*$")


def _targets(path):
    """Return [(rel, full)] for one file or a folder inside the workspace."""
    clean = str(path or ".").strip().strip("\"'")
    full = safe_path(clean)
    root = get_root()
    if os.path.isfile(full):
        rel = os.path.relpath(full, root).replace("\\", "/")
        return [(rel, full)]
    if not os.path.isdir(full):
        raise ToolError(f"Path not found: {path}")
    out = []
    for folder, dirs, names in os.walk(full):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(names):
            if is_secret(name):
                continue
            item = os.path.join(folder, name)
            try:
                if os.path.getsize(item) > 1_000_000:
                    continue
                with open(item, "rb") as f:
                    if b"\0" in f.read(4096):
                        continue
            except OSError:
                continue
            rel = os.path.relpath(item, root).replace("\\", "/")
            out.append((rel, item))
            if len(out) >= MAX_FILES:
                return out
    return out


def structure(path="."):
    """List imports, functions and classes of a file or folder."""
    lines = []
    checked = 0
    for rel, full in _targets(path):
        file_lines = []
        try:
            text = read_text(full)
        except ToolError:
            continue
        checked += 1
        if rel.lower().endswith(".py"):
            try:
                tree = ast.parse(text, filename=rel)
            except SyntaxError as error:
                file_lines.append((error.lineno or 0,
                                   "SYNTAX ERROR: " + error.msg))
            else:
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        names = ", ".join(a.name for a in node.names)
                        file_lines.append((node.lineno, "import " + names))
                    elif isinstance(node, ast.ImportFrom):
                        names = ", ".join(a.name for a in node.names)
                        module = "." * (node.level or 0) + (node.module or "")
                        file_lines.append((node.lineno,
                                           f"from {module} import {names}"))
                    elif isinstance(node, (ast.FunctionDef,
                                           ast.AsyncFunctionDef)):
                        kind = "async def" if isinstance(
                            node, ast.AsyncFunctionDef) else "def"
                        file_lines.append((node.lineno,
                                           f"{kind} {node.name}()"))
                    elif isinstance(node, ast.ClassDef):
                        file_lines.append((node.lineno,
                                           "class " + node.name))
        else:
            for number, line in enumerate(text.splitlines(), 1):
                match = HEADING_RE.match(line) if rel.lower().endswith(
                    (".md", ".markdown")) else SYMBOL_RE.match(line)
                if match:
                    file_lines.append((number, match.group(1).strip()))
        for number, text_line in sorted(file_lines):
            lines.append(f"  {rel}:{number}  {text_line}")
        if len(lines) >= MAX_LINES:
            break
    if not lines:
        return f"No symbols found in {checked} file(s)."
    result = [f"Structure of {path} ({checked} file(s)):"] + lines[:MAX_LINES]
    if len(lines) > MAX_LINES:
        result.append(f"  ... and {len(lines) - MAX_LINES} more symbols")
    return "\n".join(result)


def lint(path="."):
    """Check syntax and simple style issues. Returns a short report."""
    issues = []
    checked = 0
    for rel, full in _targets(path):
        try:
            text = read_text(full)
        except ToolError:
            continue
        checked += 1
        if rel.lower().endswith(".py"):
            try:
                ast.parse(text, filename=rel)
            except SyntaxError as error:
                issues.append(f"  {rel}:{error.lineno or 0}  "
                              f"syntax error: {error.msg}")
        lines = text.splitlines()
        for number, line in enumerate(lines, 1):
            if line.rstrip(" \t") != line:
                issues.append(f"  {rel}:{number}  trailing whitespace")
            if "\t" in line and rel.lower().endswith(".py"):
                issues.append(f"  {rel}:{number}  tab indentation")
            if len(line) > MAX_LINE_LEN and not line.lstrip().startswith("#"):
                issues.append(f"  {rel}:{number}  "
                              f"line is {len(line)} chars (max {MAX_LINE_LEN})")
            if len(issues) >= MAX_LINES:
                break
        if lines and not text.endswith(("\n", "\r")):
            issues.append(f"  {rel}:{len(lines)}  missing final newline")
        if len(issues) >= MAX_LINES:
            break
    if not issues:
        return f"Lint clean: no issues in {checked} file(s)."
    result = [f"Lint: {len(issues)} issue(s) in {checked} file(s):"] + issues
    if len(issues) >= MAX_LINES:
        result.append("  ... output capped")
    return "\n".join(result)


def clean_whitespace(text):
    """Strip trailing spaces, cap blank runs and end with one newline."""
    crlf = "\r\n" in text
    lines = text.replace("\r\n", "\n").split("\n")
    cleaned = [line.rstrip(" \t") for line in lines]
    out = []
    blanks = 0
    for line in cleaned:
        if line == "":
            blanks += 1
            if blanks <= 2:
                out.append("")
        else:
            blanks = 0
            out.append(line)
    while out and out[-1] == "":
        out.pop()
    result = ensure_newline("\n".join(out))
    return result.replace("\n", "\r\n") if crlf else result


def format_file(path, confirm=True):
    """Clean whitespace in one file through edit_file (backup + diff + y/n)."""
    full = safe_path(path)
    if is_secret(full):
        raise ToolError(".env is protected. It cannot be formatted.")
    if not os.path.isfile(full):
        raise ToolError(f"File not found: {path}")
    old = read_text(full)
    new = clean_whitespace(old)
    if old == new:
        return f"No formatting changes needed: {path}"
    return edit_file(path, new, confirm=confirm)


def check_file(path):
    """True when clean_whitespace would change this file."""
    full = safe_path(path)
    old = read_text(full)
    return old != clean_whitespace(old)


__all__ = ["check_file", "clean_whitespace", "format_file", "lint",
           "structure", "walk_files"]
