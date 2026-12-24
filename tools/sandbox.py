"""Run commands with limits and without API keys in the child environment."""
import os
import subprocess

SECRET_WORDS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD", "AUTH")
KEEP = {
    "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "HOMEDRIVE",
    "HOMEPATH", "COMSPEC", "PATHEXT", "NUMBER_OF_PROCESSORS", "OS",
    "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "APPDATA", "LOCALAPPDATA",
    "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA", "PROGRAMW6432",
    "COMMONPROGRAMFILES", "PUBLIC", "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV",
    "TERM", "LANG", "LC_ALL",
}
TIMEOUT = 60
MAX_OUTPUT = 8000


def clean_env():
    """Environment without anything that looks like a key or a token."""
    env = {}
    for key, value in os.environ.items():
        upper = key.upper()
        if upper in KEEP or not any(word in upper for word in SECRET_WORDS):
            env[key] = value
    return env


def run(command, cwd, timeout=TIMEOUT, max_output=MAX_OUTPUT):
    """Run one shell command. Returns (exit code, output, was_cut)."""
    done = subprocess.run(
        command, shell=True, cwd=cwd, capture_output=True, text=True,
        encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
        timeout=timeout, env=clean_env())
    output = (done.stdout or "") + (done.stderr or "")
    cut = len(output) > max_output
    if cut:
        output = output[:max_output] + "\n... (output cut)"
    return done.returncode, output, cut


def summary():
    return (f"ON - child env has no API keys, {TIMEOUT}s timeout, "
            f"{MAX_OUTPUT} char output cap")


__all__ = ["clean_env", "run", "summary"]
