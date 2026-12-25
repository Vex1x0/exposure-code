"""Keep tests away from the real memory, backups and recent folders."""
import os


def isolated_memory(folder):
    import core
    from core import backups, behavior, memory, workspace

    # Keep tests away from real user config/secrets.
    core.CONFIG_FILE = os.path.join(folder, "config.json")

    behavior._cache = None
    # Do not read the developer's own EXPOSURE.md (personality/settings).
    behavior.BASE_DIR = folder
    memory.MEMORY_DIR = folder
    memory.HISTORY_FILE = os.path.join(folder, "history.json")
    memory.SESSIONS_DIR = os.path.join(folder, "sessions")
    memory.INDEX_FILE = os.path.join(memory.SESSIONS_DIR, "index.json")
    memory._ready = False
    memory._active = None
    memory._session = []

    workspace.RECENT_FILE = os.path.join(folder, "recent_folders.json")
    backups.BACKUP_DIR = os.path.join(folder, "backups")
    backups.INDEX_FILE = os.path.join(backups.BACKUP_DIR, "index.json")
