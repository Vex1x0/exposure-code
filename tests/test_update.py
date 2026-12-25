"""Update system checks: no-update, update-available mock, offline, local-changed."""
import os
import sys
import urllib.error
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import updater  # noqa: E402


def main():
    # Central source of truth for the version: pyproject.toml (1.3).
    current = updater.read_local_version()
    assert current == "1.3", current

    # 1. No update available: local == latest -> "You are on the latest version".
    with patch.object(updater, "read_local_version", return_value="1.3"), \
            patch.object(updater, "backup_user_files",
                         return_value=("/tmp/update-backup", [])), \
            patch.object(updater, "restore_user_files", return_value=None):
        result = updater.perform_update(
            confirm=lambda q: True, _force_latest="1.3",
            _skip_pull=True, _skip_pip=True)
        assert result["ok"], result
        assert not result["updated"], result
        assert "latest version" in result["message"].lower(), result["message"]

    # 2. Update available: changelog shown, confirm Y, then install.
    with patch.object(updater, "read_local_version", return_value="1.3"), \
            patch.object(updater, "fetch_changelog_summary",
                         return_value=["- fix a bug", "- improve docs"]), \
            patch.object(updater, "backup_user_files",
                         return_value=("/tmp/update-backup", [])), \
            patch.object(updater, "restore_user_files", return_value=None):
        result = updater.perform_update(
            confirm=lambda q: True, _force_latest="1.4",
            _skip_pull=True, _skip_pip=True)
        assert result["ok"], result
        assert result["updated"], result
        assert "1.3" in result["message"], result["message"]

    # 3. Offline / GitHub unreachable -> friendly error, app still works.
    with patch.object(updater, "read_local_version", return_value="1.3"), \
            patch.object(updater, "origin_repo",
                         return_value=("Vex1x0", "exposure-code")), \
            patch.object(updater, "fetch_latest_version",
                         side_effect=urllib.error.URLError("no network")):
        result = updater.check_for_update()
        assert not result["ok"], result
        assert result["error"], result
        low = result["error"].lower()
        assert "internet" in low or "github" in low, result["error"]

    # 4. Local files changed -> stop and explain, do not delete user work.
    with patch.object(updater, "read_local_version", return_value="1.3"), \
            patch.object(updater, "fetch_changelog_summary",
                         return_value=["- fix a bug"]), \
            patch.object(updater, "backup_user_files",
                         return_value=("/tmp/update-backup", [])), \
            patch.object(updater, "restore_user_files", return_value=None), \
            patch.object(updater, "local_changes",
                         return_value=[" M config.json"]), \
            patch.object(updater, "git_available", return_value=True), \
            patch.object(updater, "is_git_repo", return_value=True):
        result = updater.perform_update(
            confirm=lambda q: True, _force_latest="1.4", _skip_pip=True)
        assert not result["updated"], result
        assert not result["ok"], result
        assert "local file changes" in result["message"], result["message"]

    print("UPDATE PASS")


if __name__ == "__main__":
    main()
