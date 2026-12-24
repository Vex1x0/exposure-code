"""EXPOSURE CODE - terminal AI coding assistant.

Run:  exposure                        (global command, workspace = current folder)
      python exposure.py              (same UI when run from the project folder)
      python exposure.py my-folder    (work in another folder)
      python exposure.py --cli        (classic terminal chat)
"""
import os
import sys
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)  # so "import core" works from any folder

try:
    import tools
    from core import chat, load_config, load_env, log_error, mcp
    from ui import banner, terminal
except ImportError as error:
    print(f"Missing library: {error}")
    print("Run this first:  pip install -r requirements.txt")
    sys.exit(1)


def _args():
    """Command line arguments without UI flags."""
    return [arg for arg in sys.argv[1:] if arg != "--cli"]


def pick_folder():
    """Workspace is the folder where the command was typed, unless one is given."""
    args = _args()
    if args:
        return os.path.abspath(os.path.expanduser(args[0]))
    return os.getcwd()


def main():
    load_env()
    config = load_config()
    folder = pick_folder()
    if not os.path.isdir(folder):
        if _args():
            terminal.error(f"Folder not found: {folder}")
            return
        os.makedirs(folder, exist_ok=True)
    # Connect MCP servers in the background (like opencode) so the first
    # message and /mcp do not wait for them. Silent when there are none.
    threading.Thread(target=mcp.connect, kwargs={"config": config, "quiet": True},
                     daemon=True).start()
    tools.set_root(folder)

    if "--cli" in sys.argv:
        banner.show_banner(config, tools.get_root())
        chat.run(config)
        return

    try:
        from ui.app import run_app
    except ImportError as error:
        terminal.warn(f"Textual UI unavailable ({error}). Using classic CLI.")
        banner.show_banner(config, tools.get_root())
        chat.run(config)
        return
    run_app(config, folder)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # last safety net: never crash with a traceback
        log_error("main", error)
        print(f"Fatal error: {error} (saved to logs/error.log)")
