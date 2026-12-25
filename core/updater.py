"""Safe self-update for Vex CLI / Exposure Code.

Beginner-safe rules:
- no auto update
- no force/reset
- never overwrite user config/secrets
- fast-forward pull only
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime

from core import BASE_DIR, log_error

REPO_FALLBACK = "Vex1x0/exposure-code"
TIMEOUT = 8


def _run(args, cwd=None, timeout=60):
    return subprocess.run(
        args,
        cwd=cwd or BASE_DIR,
        capture_output=True,
        text=True,
        timeout=timeout,
        shell=False,
    )


def _git(*args, timeout=30):
    return _run(["git", *args], cwd=BASE_DIR, timeout=timeout)


def git_available():
    try:
        r = _git("--version", timeout=10)
        return r.returncode == 0
    except Exception:
        return False


def is_git_repo():
    try:
        r = _git("rev-parse", "--is-inside-work-tree", timeout=10)
        return r.returncode == 0 and r.stdout.strip() == "true"
    except Exception:
        return False


def origin_repo():
    """Return (owner, repo) from origin URL, or fallback."""
    try:
        r = _git("remote", "get-url", "origin", timeout=10)
        url = (r.stdout or "").strip() if r.returncode == 0 else ""
    except Exception:
        url = ""
    m = re.search(r"github\.com[:/](?P<owner>[^/]+)/(?P<repo>[^/.]+)(?:\.git)?$", url)
    if m:
        return m.group("owner"), m.group("repo")
    owner, repo = REPO_FALLBACK.split("/", 1)
    return owner, repo


def read_local_version():
    path = os.path.join(BASE_DIR, "pyproject.toml")
    try:
        text = open(path, "r", encoding="utf-8").read()
    except Exception:
        return "unknown"
    m = re.search(r'(?m)^version\s*=\s*"([^"]+)"\s*$', text)
    return m.group(1).strip() if m else "unknown"


def _version_tuple(value):
    parts = []
    for piece in str(value or "").strip().lstrip("v").split("."):
        num = re.match(r"(\d+)", piece)
        parts.append(int(num.group(1)) if num else -1)
    return tuple(parts or [0])


def is_newer(latest, current):
    return _version_tuple(latest) > _version_tuple(current)


def _http_json(url, timeout=TIMEOUT):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Vex-CLI-Updater",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _http_text(url, timeout=TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": "Vex-CLI-Updater"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_latest_version(owner, repo):
    # Try raw pyproject on main first (simple, no API rate limit pressure).
    raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/main/pyproject.toml"
    text = _http_text(raw_url, timeout=TIMEOUT)
    m = re.search(r'(?m)^version\s*=\s*"([^"]+)"\s*$', text)
    if not m:
        raise ValueError("Could not read latest version from GitHub.")
    return m.group(1).strip()


def fetch_changelog_summary(owner, repo, current_version, limit=5):
    """Return list of short lines describing what's new."""
    out = []
    try:
        data = _http_json(
            f"https://api.github.com/repos/{owner}/{repo}/commits?per_page={limit}&sha=main",
            timeout=TIMEOUT,
        )
        if isinstance(data, list):
            for item in data:
                msg = ""
                if isinstance(item, dict):
                    commit = item.get("commit") or {}
                    msg = str((commit.get("message") or "")).splitlines()[0].strip()
                if msg:
                    msg = re.sub(r"\s+", " ", msg).strip()
                    if msg and msg not in out:
                        out.append(msg[:120])
                if len(out) >= limit:
                    break
    except Exception:
        pass
    if not out:
        out = [f"New version is available (v{current_version} -> latest)."]
    return out


def local_changes():
    """Return porcelain status lines, or ['__status_error__'] on failure."""
    try:
        r = _git("status", "--porcelain", timeout=15)
        if r.returncode != 0:
            return ["__status_error__"]
        return [line for line in (r.stdout or "").splitlines() if line.strip()]
    except Exception:
        return ["__status_error__"]


def backup_user_files():
    """Backup config.json and account.json. Returns (backup_dir, backed_up)."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = os.path.join(BASE_DIR, "memory", "update_backups", stamp)
    os.makedirs(backup_dir, exist_ok=True)
    backed = []

    config_path = os.path.join(BASE_DIR, "config.json")
    if os.path.isfile(config_path):
        dst = os.path.join(backup_dir, "config.json")
        shutil.copy2(config_path, dst)
        backed.append(("config.json", config_path, dst))

    # account.json from memory dir (same location core.account uses)
    try:
        from core import account
        account_path = account._path()
    except Exception:
        account_path = os.path.join(BASE_DIR, "memory", "account.json")
    if os.path.isfile(account_path):
        dst = os.path.join(backup_dir, "account.json")
        shutil.copy2(account_path, dst)
        backed.append(("account.json", account_path, dst))

    return backup_dir, backed


def restore_user_files(backed):
    """Restore backed up user files (never overwrite user's copy)."""
    for _name, original_path, backup_path in backed:
        try:
            if os.path.isfile(backup_path):
                os.makedirs(os.path.dirname(original_path), exist_ok=True)
                shutil.copy2(backup_path, original_path)
        except Exception as error:
            log_error("restore user file after update", error)


def _friendly_net_error(error):
    msg = str(error).lower()
    if "timed out" in msg or "timeout" in msg:
        return "Cannot reach GitHub right now (it took too long). Check your internet and try again."
    return "Cannot reach GitHub right now. Check your internet and try again. The app still works."


def run_ff_pull():
    """Fast-forward only pull. Returns (ok, message)."""
    try:
        r = _git("pull", "--ff-only", "--no-rebase", timeout=120)
    except FileNotFoundError:
        return False, "Git is not installed on this computer. I cannot auto-update without Git."
    except subprocess.TimeoutExpired:
        return False, "Update took too long. Check your internet and try again."
    except Exception as error:
        return False, f"Could not run update: {error}"

    out = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
    if r.returncode == 0:
        return True, out or "Updated."

    low = out.lower()
    if "not a git repository" in low:
        return False, "This Vex CLI folder is not a Git install, so auto update cannot run."
    if "ff-only" in low or "diverg" in low or "not possible to fast-forward" in low:
        return False, (
            "Update stopped because your local version and GitHub version do not match in a simple way. "
            "No files were forced or reset. Ask for help before updating this folder."
        )
    if "conflict" in low:
        return False, "Update stopped because of a file conflict. No files were deleted."
    if "could not resolve host" in low or "failed to connect" in low or "unable to access" in low:
        return False, "Cannot reach GitHub right now. Check your internet and try again."
    if "local changes" in low or "would be overwritten" in low:
        return False, "Update stopped because you have local file changes. Your work was not deleted."
    return False, out or "Update failed. Your app is still okay."


def run_pip_install():
    """Install requirements with current Python. Returns (ok, message)."""
    req = os.path.join(BASE_DIR, "requirements.txt")
    if not os.path.isfile(req):
        return True, "No requirements.txt found (skipped)."
    try:
        r = _run([sys.executable, "-m", "pip", "install", "-r", req], cwd=BASE_DIR, timeout=300)
    except subprocess.TimeoutExpired:
        return False, "Installing requirements took too long. You can run: pip install -r requirements.txt"
    except Exception as error:
        return False, f"Could not install requirements: {error}"
    out = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
    if r.returncode == 0:
        return True, "Requirements installed."
    tail = "\n".join(out.splitlines()[-6:]).strip()
    return False, "Could not install requirements. " + (tail or "Try again later.")


def check_for_update():
    """Return dict with check result. Never raises for normal offline cases."""
    current = read_local_version()
    owner, repo = origin_repo()
    result = {
        "ok": True,
        "current": current,
        "latest": None,
        "update_available": False,
        "changelog": [],
        "owner": owner,
        "repo": repo,
        "error": "",
    }
    try:
        latest = fetch_latest_version(owner, repo)
        result["latest"] = latest
        result["update_available"] = is_newer(latest, current)
        if result["update_available"]:
            result["changelog"] = fetch_changelog_summary(owner, repo, current)
        return result
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, socket.timeout) as error:
        result["ok"] = False
        result["error"] = _friendly_net_error(error)
        return result
    except Exception as error:
        log_error("update check", error)
        result["ok"] = False
        result["error"] = "Could not check for updates right now. Check your internet and try again. The app still works."
        return result


def perform_update(confirm, *, _force_latest=None, _skip_pull=False, _skip_pip=False):
    """Run the full safe update flow.

    confirm(question) -> bool
    Test hooks (_force_latest/_skip_pull/_skip_pip) are for local tests only.
    Returns a dict with ok/message/lines/updated.
    """
    lines = []
    current = read_local_version()
    owner, repo = origin_repo()

    # 1/2: check version
    try:
        latest = _force_latest or fetch_latest_version(owner, repo)
    except Exception as error:
        log_error("update check", error)
        msg = _friendly_net_error(error) if isinstance(
            error, (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, socket.timeout)
        ) else "Could not check for updates right now. Check your internet and try again. The app still works."
        return {"ok": False, "updated": False, "message": msg, "lines": [f"Current version: {current}"]}

    lines.append(f"Current version: {current}")
    lines.append(f"Latest version:  {latest}")

    if not is_newer(latest, current):
        return {
            "ok": True,
            "updated": False,
            "message": "You are on the latest version.",
            "lines": [f"Current version: {current}"],
        }

    # 3: changelog summary
    changes = fetch_changelog_summary(owner, repo, current)
    lines.append("")
    lines.append("What will be updated:")
    for item in changes:
        lines.append(f"- {item}")

    # 4: confirm
    if not confirm(f"Update Vex CLI from {current} to {latest}?"):
        return {
            "ok": True,
            "updated": False,
            "message": "Update cancelled. Nothing was changed.",
            "lines": lines,
        }

    # 5: backup user files
    try:
        backup_dir, backed = backup_user_files()
    except Exception as error:
        log_error("update backup", error)
        return {
            "ok": False,
            "updated": False,
            "message": "Could not make a safety backup. Update stopped. Nothing was changed.",
            "lines": lines,
        }
    lines.append("")
    lines.append(f"Safety backup saved: {backup_dir}")

    # basic checks
    if not _skip_pull and (not git_available() or not is_git_repo()):
        return {
            "ok": False,
            "updated": False,
            "message": "This folder is not a Git install, so auto update cannot run. Your app is still okay.",
            "lines": lines,
        }

    # 7: local changes/conflict guard
    if not _skip_pull:
        changes_local = local_changes()
        if changes_local == ["__status_error__"]:
            return {
                "ok": False,
                "updated": False,
                "message": "Could not check local files. Update stopped to protect your work.",
                "lines": lines,
            }
        if changes_local:
            lines.append("")
            lines.append("Local files with changes (kept safe):")
            for item in changes_local[:10]:
                lines.append(f"- {item}")
            if len(changes_local) > 10:
                lines.append(f"- ... and {len(changes_local) - 10} more")
            return {
                "ok": False,
                "updated": False,
                "message": "Update stopped because you have local file changes. Your work was not deleted. Save/backup your changes, then try again.",
                "lines": lines,
            }

    # 6: git pull --ff-only
    if not _skip_pull:
        ok, msg = run_ff_pull()
        if not ok:
            restore_user_files(backed)
            return {"ok": False, "updated": False, "message": msg, "lines": lines}

    # 5b: restore user config/secrets after pull (never overwrite)
    restore_user_files(backed)

    # 8: pip install
    if not _skip_pip:
        pip_ok, pip_msg = run_pip_install()
        if not pip_ok:
            return {
                "ok": False,
                "updated": True,
                "message": "Code was updated, but installing requirements failed. " + pip_msg,
                "lines": lines + ["", "Try this command:", f"{sys.executable} -m pip install -r requirements.txt"],
            }

    new_version = read_local_version()
    lines.append("")
    lines.append(f"Updated version: {new_version}")
    lines.append("Please restart Vex CLI.")
    return {
        "ok": True,
        "updated": True,
        "message": f"Update complete. Now on version {new_version}. Please restart Vex CLI.",
        "lines": lines,
    }
