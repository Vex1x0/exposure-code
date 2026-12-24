"""Find and run the project tests (pytest if installed, else unittest)."""
import importlib.util
import os
import subprocess
import sys

from tools import get_root
from tools import sandbox

TIMEOUT = 300
MAX_OUTPUT = 12000


def has_tests(root=None):
    root = root or get_root()
    if os.path.isdir(os.path.join(root, "tests")):
        return True
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in
                   {".git", "__pycache__", ".venv", "venv", "node_modules"}]
        if any(name.startswith("test_") and name.endswith(".py")
               for name in files):
            return True
    return False


def command(extra=""):
    if importlib.util.find_spec("pytest"):
        base = [sys.executable, "-m", "pytest", "-q"]
    else:
        base = [sys.executable, "-m", "unittest", "discover", "-v"]
    return base + ([extra] if extra else [])


def run(extra="", timeout=TIMEOUT):
    """Return (exit code, output). Raises ValueError when no tests exist."""
    root = get_root()
    if not has_tests(root):
        raise ValueError("No tests found in this workspace.")
    done = subprocess.run(
        command(extra), cwd=root, capture_output=True, text=True,
        encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
        timeout=timeout, env=sandbox.clean_env())
    output = (done.stdout or "") + (done.stderr or "")
    if len(output) > MAX_OUTPUT:
        output = output[:MAX_OUTPUT] + "\n... (test output cut)"
    return done.returncode, output


__all__ = ["command", "has_tests", "run"]
