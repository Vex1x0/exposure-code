"""Find secret-looking values in project files.

It only returns file, line and kind. A value is never returned or printed.
"""
import os
import re

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".ruff_cache",
             ".mypy_cache", "node_modules", ".venv", "venv", "dist", "build"}
PLACEHOLDER = re.compile(
    r"your[_-]?|here|example|placeholder|changeme|change_me|xxx+|<[^>]+>|"
    r"none|null|true|false|\.\.\.|os\.getenv|os\.environ|env\(|getenv\(|"
    r"\[REDACTED\]|redacted|dummy|test[_-]?key|fake", re.I)

PATTERNS = [
    ("openai/anthropic key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("openrouter key", re.compile(r"\bsk-or-v1-[A-Za-z0-9_-]{16,}")),
    ("groq key", re.compile(r"\bgsk_[A-Za-z0-9]{20,}")),
    ("github token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}")),
    ("github fine token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}")),
    ("aws key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]
ASSIGN = re.compile(
    r"(?i)\b(api[_-]?key|token|secret|password|passwd|authorization|auth[_-]?key)"
    r"\b\s*[:=]\s*(['\"])([^'\"]{8,})\2")
ENV_LINE = re.compile(
    r"^\s*((?:[A-Z0-9]+_)*(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD)|API_KEY|TOKEN)"
    r"\s*=\s*(.+?)\s*$")


def _placeholder(value):
    clean = value.strip("'\"").strip()
    return (bool(PLACEHOLDER.search(value)) or not clean
            or len(clean) < 8 or clean.isdigit() or clean.lower() in (
                "yes", "no", "on", "off", "auto"))


def _line_kinds(line):
    kinds = []
    for kind, pattern in PATTERNS:
        if pattern.search(line):
            kinds.append(kind)
    for match in ASSIGN.finditer(line):
        if not _placeholder(match.group(3)):
            kinds.append("assigned " + match.group(1).lower())
    env = ENV_LINE.match(line)
    if env and not _placeholder(env.group(2)):
        kinds.append("env value " + env.group(1))
    return kinds


def scan(root, include_env=False, max_bytes=3_000_000):
    """Return [(relative path, line number, kind)] for one folder."""
    findings = []
    root = os.path.realpath(root)
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            if not include_env and (name == ".env" or name.startswith(".env.")):
                continue
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, root).replace("\\", "/")
            try:
                if os.path.getsize(path) > max_bytes:
                    continue
                with open(path, "rb") as f:
                    raw = f.read()
            except OSError:
                continue
            if b"\0" in raw:
                continue
            text = raw.decode("utf-8", "ignore")
            for number, line in enumerate(text.splitlines(), 1):
                kinds = _line_kinds(line)
                if kinds:
                    findings.append((rel, number, ", ".join(kinds)))
    return findings


def format_findings(findings):
    """File:line + kind only, never the value."""
    if not findings:
        return ["No secret-looking values found."]
    lines = [f"{len(findings)} secret-looking line(s):"]
    lines += [f"  {rel}:{number}  {kind}"
              for rel, number, kind in findings]
    return lines


__all__ = ["format_findings", "scan"]
