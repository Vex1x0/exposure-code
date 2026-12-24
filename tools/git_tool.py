"""Git helpers used by the /git command. Nothing is pushed automatically."""
import os
import shutil
import subprocess

from tools import ToolError, get_root

MAX_OUTPUT = 6000


def _git():
    found = shutil.which("git")
    if found:
        return found
    for path in (r"C:\Program Files\Git\cmd\git.exe",
                 r"C:\Program Files (x86)\Git\cmd\git.exe"):
        if os.path.isfile(path):
            return path
    raise ToolError("git is not installed or not in PATH.")


def run(*args, timeout=60):
    """Run git in the workspace. Returns its output."""
    try:
        done = subprocess.run(
            [_git()] + [str(arg) for arg in args], cwd=get_root(),
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ToolError("git took too long and was stopped.")
    output = (done.stdout or "") + (done.stderr or "")
    if len(output) > MAX_OUTPUT:
        output = output[:MAX_OUTPUT] + "\n... (git output cut)"
    return output.strip() or f"(git exit code {done.returncode})"


def status():
    return run("status", "--short", "--branch")


def diff(arg=""):
    return run("diff", *([arg] if arg else []))


def log(count=10):
    return run("log", f"-{int(count)}", "--oneline", "--decorate")


def add(path="."):
    return run("add", path)


def commit(message):
    if not str(message or "").strip():
        raise ToolError("Usage: /git commit <message>")
    add(".")
    return run("commit", "-m", str(message))


def branch(name=None):
    return run("branch", *([name] if name else []))


def checkout(name):
    if not str(name or "").strip():
        raise ToolError("Usage: /git checkout <branch>")
    return run("checkout", str(name))


__all__ = ["add", "branch", "checkout", "commit", "diff", "log", "run",
           "status"]
