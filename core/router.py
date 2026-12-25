"""Router: sends input to a /command or to the AI brain."""
from commands.account import cmd_account
from commands.advanced import (
    cmd_diff,
    cmd_format,
    cmd_git,
    cmd_index,
    cmd_lint,
    cmd_memory,
    cmd_permission,
    cmd_remember,
    cmd_rollback,
    cmd_route,
    cmd_sandbox,
    cmd_secrets,
    cmd_structure,
    cmd_test,
    cmd_tokens,
)
from commands.clear import cmd_clear
from commands.config_cmd import cmd_config
from commands.edit import cmd_create, cmd_edit
from commands.export import cmd_export, cmd_import
from commands.help import cmd_help
from commands.mcp import cmd_mcp
from commands.model import cmd_model
from commands.open import cmd_open
from commands.read import cmd_list, cmd_read
from commands.run import cmd_run
from commands.sessions import cmd_delete, cmd_new, cmd_rename, cmd_sessions, cmd_switch
from commands.undo import cmd_undo
from commands.update import cmd_update
from core import brain, log_error
from providers.openrouter import AIError
from tools import ToolError
from ui import terminal

COMMANDS = {
    "help": cmd_help,
    "mcp": cmd_mcp,
    "model": cmd_model,
    "open": cmd_open,
    "read": cmd_read,
    "edit": cmd_edit,
    "create": cmd_create,
    "run": cmd_run,
    "list": cmd_list,
    "clear": cmd_clear,
    "new": cmd_new,
    "sessions": cmd_sessions,
    "switch": cmd_switch,
    "rename": cmd_rename,
    "delete": cmd_delete,
    "update": cmd_update,
    "undo": cmd_undo,
    "index": cmd_index,
    "secrets": cmd_secrets,
    "git": cmd_git,
    "test": cmd_test,
    "permission": cmd_permission,
    "sandbox": cmd_sandbox,
    "rollback": cmd_rollback,
    "remember": cmd_remember,
    "memory": cmd_memory,
    "route": cmd_route,
    "tokens": cmd_tokens,
    "lint": cmd_lint,
    "structure": cmd_structure,
    "format": cmd_format,
    "diff": cmd_diff,
    "config": cmd_config,
    "export": cmd_export,
    "import": cmd_import,
    "account": cmd_account,
}


def route(text, state, on_delta=None):
    """Handle one line from the user. Returns False when the user wants to exit."""
    if not text.startswith("/"):
        brain.reply(text, state, on_delta=on_delta)
        return True

    parts = text[1:].split(maxsplit=1)
    name = parts[0].lower() if parts else ""
    arg = parts[1] if len(parts) > 1 else ""

    if name in ("exit", "quit"):
        return False
    handler = COMMANDS.get(name)
    if handler is None:
        terminal.error(f"Unknown command: /{name}. Type /help")
        return True

    try:
        handler(arg, state)
    except (ToolError, AIError) as error:
        log_error(f"/{name}", error)
        terminal.error(str(error))
    except Exception as error:
        log_error(f"/{name}", error)
        terminal.error(f"/{name} failed: {error} (saved to logs/error.log)")
    return True
