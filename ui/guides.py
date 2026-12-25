"""Plain-language guides for every Command Center entry.

Written for people who are new to coding: what a command does, how to use
it, examples, and the slash command you can type in the chat box.
"""

GUIDES = {
    "model": {
        "title": "Switch model",
        "what": "Choose which AI brain answers your messages. Some models "
                "are faster, some are smarter, and some can see images.",
        "steps": (
            "Click 'Choose a model' below.",
            "Click the model you want in the list.",
            "Your choice is saved and stays locked after a restart. "
            "Pick 'Auto (pick for me)' to let EXPOSURE choose for you.",
        ),
        "examples": (
            "Use a vision model when you paste a picture.",
            "Pick Auto for everyday questions.",
        ),
        "command": "/model",
        "action": "Choose a model",
    },
    "personality": {
        "title": "Switch personality",
        "what": "Change the style of the AI's answers, like a teacher, "
                "a student, or a normal helper. Each style is a file in "
                "the personalities folder.",
        "steps": (
            "Click 'Choose a style' below.",
            "Click one of the style names in the list.",
            "The new style is saved in EXPOSURE.md and used right away.",
        ),
        "examples": (
            "Teacher explains things step by step for beginners.",
            "Normal is a calm helper for everyday work.",
        ),
        "command": "personalities/ folder",
        "action": "Choose a style",
    },
    "new": {
        "title": "New session (new chat)",
        "what": "Start a fresh conversation with empty memory. Old chats "
                "are never deleted, they stay in your session list.",
        "steps": (
            "Click 'Start a new chat' below.",
            "Type your new question in the chat box.",
        ),
        "examples": ("/new", "/new Website project"),
        "command": "/new [name]",
        "action": "Start a new chat",
    },
    "session": {
        "title": "Switch session (my chats)",
        "what": "See all your saved chats and continue any of them. Each "
                "chat remembers its own messages and folder.",
        "steps": (
            "Click 'Show my chats' below.",
            "Click the chat you want to continue.",
        ),
        "examples": ("/sessions", "/switch 1"),
        "command": "/sessions",
        "action": "Show my chats",
    },
    "mcp": {
        "title": "MCP servers (extra tools)",
        "what": "MCP (Model Context Protocol) lets you connect extra tool "
                "servers. EXPOSURE shows each server's status and the "
                "tools it offers. It is discovery only: no tool is ever "
                "called for you.",
        "steps": (
            "Servers live in mcp.json. Copy mcp.json.example to mcp.json "
            "and add your own.",
            "Click 'Show MCP servers' below to connect and list every tool.",
            "Use the MCP Tools button/panel to browse tools by server.",
            "Use /mcp reload after you edit mcp.json.",
        ),
        "examples": (
            "/mcp",
            "/mcp reload",
            "/mcp tools <name>",
            "/mcp stop <name>",
        ),
        "command": "/mcp",
        "action": "Show MCP servers",
    },
    "mcp_tools": {
        "title": "MCP tools",
        "what": "Shows the tools each configured MCP server provides. "
                "This is a read-only list so you can see what is available "
                "before using MCP commands.",
        "steps": (
            "Open this panel from the MCP category or from the MCP Servers screen.",
            "Pick a server name mentally and use /mcp tools <name> in chat for details.",
            "Press Back or Esc to return to the previous menu level.",
        ),
        "examples": (
            "/mcp tools my-server",
        ),
        "command": "/mcp tools <name>",
        "action": "Show MCP tools",
    },
    "settings": {
        "title": "Settings",
        "what": "Show the current setup in one place: folder, model, API "
                "key, theme and limits. This is a read-only view.",
        "steps": (
            "Click 'Show settings' below to view the values.",
            "To change a value, edit config.json or use the other menu "
            "commands.",
        ),
        "examples": ("Good first check if the AI is not answering.",),
        "command": "config.json",
        "action": "Show settings",
    },
    "status": {
        "title": "Status",
        "what": "Show what EXPOSURE is doing right now: active chat, "
                "model, mode, folder and token use.",
        "steps": (
            "Click 'Show status' below to open the summary.",
            "Use it when a reply looks wrong and you want to check the "
            "active model and folder.",
        ),
        "examples": ("Check which model is locked before asking a question.",),
        "command": "Ctrl+P > View status",
        "action": "Show status",
    },
    "theme": {
        "title": "Switch theme (colors)",
        "what": "Change the colors of the whole interface. Tokyo Night is "
                "the default: calm dark blue with soft text.",
        "steps": (
            "Click 'Pick a theme' below.",
            "Click the theme name in the list.",
            "The choice is saved and restored next time you open EXPOSURE.",
        ),
        "examples": ("Tokyo Night for daily use.", "Matrix for a green neon look."),
        "command": "Ctrl+P > Switch theme",
        "action": "Pick a theme",
    },
    "thinking": {
        "title": "Thinking mode",
        "what": "Ask the AI to think longer before answering. Better for "
                "hard problems, slower for simple questions.",
        "steps": (
            "Click 'Use Thinking mode' below to turn it on.",
            "Click it again to go back to Normal mode.",
        ),
        "examples": ("Use for planning a big project.", "Normal mode is fine for small edits."),
        "command": "Ctrl+P > Thinking mode",
        "action": "Use Thinking mode",
    },
    "fast": {
        "title": "Fast mode",
        "what": "Short answers with fewer steps. Good for quick questions "
                "like fixing a typo or renaming things.",
        "steps": (
            "Click 'Use Fast mode' below to turn it on.",
            "Click it again to go back to Normal mode.",
        ),
        "examples": ("Use for short, direct answers.",),
        "command": "Ctrl+P > Fast mode",
        "action": "Use Fast mode",
    },
    "agent": {
        "title": "Agent mode",
        "what": "Lets the AI work in small steps by itself: read files, "
                "edit code, run tests, and fix errors. Best for bigger tasks.",
        "steps": (
            "Click the button below to turn it ON or OFF.",
            "The choice is saved and stays after a restart.",
            "When ON, you see a checklist in the chat as the AI works.",
        ),
        "examples": ("Turn ON for: 'build a login page'.", "Turn OFF for simple questions."),
        "command": "Ctrl+P > Agent mode",
        "toggle": True,
    },
    "permission": {
        "title": "Permission mode",
        "what": "How much the AI may do without asking you first. ask "
                "confirms risky actions, read only looks (never writes, "
                "never runs commands), full skips the y/n questions while "
                "the guardrail still blocks dangerous commands.",
        "steps": (
            "Click 'Next permission mode' below to cycle ASK > READ > FULL.",
            "The new mode is saved and used right away.",
        ),
        "examples": ("Keep ASK while you are still learning.",),
        "command": "Ctrl+P > Permission",
        "action": "Next permission mode",
    },
    "account": {
        "title": "Account",
        "what": "Local switches such as usage telemetry. This Alpha build "
                "has no online backend, so nothing leaves your computer.",
        "steps": (
            "Click 'Show account' below to see every switch.",
            "Turn one on or off with /account enable <name> or "
            "/account disable <name>.",
        ),
        "examples": ("/account disable telemetry",),
        "command": "/account",
        "action": "Show account",
    },
    "run_tests": {
        "title": "Run tests",
        "what": "Run the project's tests and show which ones pass or fail. "
                "Running them changes nothing in your files.",
        "steps": (
            "Click 'Run tests' below, or type /test in the chat box.",
            "The results appear in the chat.",
        ),
        "examples": ("/test",),
        "command": "/test",
        "action": "Run tests",
    },
    "lint": {
        "title": "Lint project",
        "what": "Check the code for style issues and simple mistakes "
                "without running it.",
        "steps": (
            "Click 'Check the code' below, or type /lint.",
            "Read the list of issues in the chat.",
        ),
        "examples": ("/lint",),
        "command": "/lint",
        "action": "Check the code",
    },
    "secrets": {
        "title": "Scan secrets",
        "what": "Look for API keys and passwords left inside the project. "
                "Only file names and line numbers are shown, never the "
                "values themselves.",
        "steps": (
            "Click 'Scan for secrets' below, or type /secrets.",
            "Remove anything it finds before sharing the code.",
        ),
        "examples": ("/secrets",),
        "command": "/secrets",
        "action": "Scan for secrets",
    },
    "index": {
        "title": "Build code index",
        "what": "Make a map of the codebase so the AI can find functions "
                "and files faster.",
        "steps": (
            "Click 'Build the index' below, or type /index build.",
            "Rebuild it after big changes to keep the map fresh.",
        ),
        "examples": ("/index build",),
        "command": "/index build",
        "action": "Build the index",
    },
    "memory": {
        "title": "Show project memory",
        "what": "Notes EXPOSURE keeps about this project, so it remembers "
                "your decisions across sessions.",
        "steps": (
            "Click 'Show memory' below, or type /memory.",
            "The notes appear in the chat.",
        ),
        "examples": ("/memory",),
        "command": "/memory",
        "action": "Show memory",
    },
    "export": {
        "title": "Export chat",
        "what": "Save the current chat to a file. Secrets and API keys are "
                "removed automatically before writing.",
        "steps": (
            "Click 'Export this chat' below, or type /export.",
            "The redacted file is safe to keep or share.",
        ),
        "examples": ("/export",),
        "command": "/export",
        "action": "Export this chat",
    },
    "open_behavior": {
        "title": "Open EXPOSURE.md (AI rules)",
        "what": "Open the file that tells the AI how to behave. You can add "
                "your own rules in plain words.",
        "steps": (
            "Click 'Open EXPOSURE.md' below.",
            "Edit the file in your text editor and save it.",
            "Go back to Commands and click 'Reload behavior' to apply it.",
        ),
        "examples": ("Add under '## Instructions': Always answer in Indonesian.",),
        "command": "EXPOSURE.md",
        "action": "Open EXPOSURE.md",
    },
    "reload_behavior": {
        "title": "Reload behavior",
        "what": "Read EXPOSURE.md again after you changed it, so the AI "
                "uses your new rules without restarting.",
        "steps": (
            "Edit and save EXPOSURE.md first.",
            "Click 'Reload behavior' below.",
            "The new rules are active right away.",
        ),
        "examples": ("Use after changing Guardrail, Confirm write or your rules.",),
        "command": "EXPOSURE.md",
        "action": "Reload behavior",
    },
    "guardrail": {
        "title": "Guardrail (safe mode)",
        "what": "Safety switch. When ON, risky commands ask for your "
                "permission before they run.",
        "steps": (
            "Click the button below to turn it ON or OFF.",
            "The choice is saved in EXPOSURE.md right away.",
        ),
        "examples": ("Keep it ON when you are new to coding.",),
        "command": "EXPOSURE.md",
        "toggle": True,
    },
    "confirm_write": {
        "title": "Confirm write (ask before changes)",
        "what": "When ON, the AI asks before it creates, edits or deletes a "
                "file. You always see what will change first.",
        "steps": (
            "Click the button below to turn it ON or OFF.",
            "The choice is saved in EXPOSURE.md right away.",
        ),
        "examples": ("Keep it ON to stay in control of your files.",),
        "command": "EXPOSURE.md",
        "toggle": True,
    },
    "auto_fix": {
        "title": "Auto fix (repair failed tests)",
        "what": "When ON and Agent mode is ON, the AI reads a failed test "
                "or command, fixes the code and tries again (up to 3 times).",
        "steps": (
            "Click the button below to turn it ON or OFF.",
            "The choice is saved in EXPOSURE.md right away.",
        ),
        "examples": ("Great for coding tasks with tests.",),
        "command": "EXPOSURE.md",
        "toggle": True,
    },
    "auto_switch": {
        "title": "Auto switch (auto model pick)",
        "what": "When ON, EXPOSURE picks a model for each message by "
                "itself. When OFF, the locked model is always used.",
        "steps": (
            "Click the button below to turn it ON or OFF.",
            "The choice is saved in EXPOSURE.md right away.",
        ),
        "examples": ("Turn ON to let EXPOSURE choose the best model.",),
        "command": "EXPOSURE.md",
        "toggle": True,
    },
    "open_folder": {
        "title": "Open folder (change workspace)",
        "what": "Choose the folder the AI works in. It reads and creates "
                "files only inside this folder.",
        "steps": (
            "Click 'Choose a folder' below.",
            "Type the folder path and press Enter. Relative paths start "
            "from the current folder.",
        ),
        "examples": ("Type: projects/my-website",),
        "command": "/open <path>",
        "action": "Choose a folder",
    },
    "recent_folders": {
        "title": "Recent folders",
        "what": "See folders you used before and jump back to one with a "
                "single click.",
        "steps": (
            "Click 'Show recent folders' below.",
            "Click the folder you want in the list.",
        ),
        "examples": ("Jump back to a project you opened yesterday.",),
        "command": "Ctrl+P > Recent folders",
        "action": "Show recent folders",
    },
    "reset_usage": {
        "title": "Reset usage",
        "what": "Clear today's API request counters for every provider. "
                "It does not change your API keys.",
        "steps": (
            "Click 'Reset usage' below.",
            "Confirm with Yes. Counters start again from zero.",
        ),
        "examples": ("Use when the usage bars look stuck.",),
        "command": "Ctrl+P > Reset usage",
        "action": "Reset usage",
    },
    "update": {
        "title": "Update Vex CLI",
        "what": "Check GitHub for a newer Vex CLI version. If there is an update, "
                "it shows what changed and asks before installing. Your config and "
                "secrets are backed up and never overwritten.",
        "steps": (
            "Click 'Check for updates' below (or type /update).",
            "If an update is available, read the changes and confirm with Yes/No.",
            "If local files were changed, update stops safely so your work is not lost.",
            "After a successful update, restart Vex CLI.",
        ),
        "examples": ("vex update", "/update"),
        "command": "/update",
        "action": "Check for updates",
    },
    "help": {
        "title": "Help",
        "what": "Show every command and keyboard shortcut in one list.",
        "steps": (
            "Click 'Open help' below.",
            "Close it with Esc or the Close button.",
        ),
        "examples": ("Type /help in the chat box at any time.",),
        "command": "/help",
        "action": "Open help",
    },
}


def guide_for(key):
    return GUIDES.get(key) or {
        "title": str(key).replace("_", " ").title(),
        "what": "No extra guide for this command yet.",
        "steps": ("Press Enter to run it.",),
        "examples": (),
        "command": "",
        "action": "Run command",
    }


def plain_guide(key, state=None):
    """Guide as plain text, used by info screens such as MCP."""
    guide = guide_for(key)
    lines = [guide["title"].upper(), "", "WHAT IT DOES", guide["what"]]
    if state is not None:
        lines += ["", f"CURRENT STATE: {state}"]
    lines += ["", "HOW TO USE"]
    for number, step in enumerate(guide.get("steps", ()), 1):
        lines.append(f"  {number}. {step}")
    examples = guide.get("examples") or ()
    if examples:
        lines += ["", "EXAMPLES"]
        for example in examples:
            lines.append(f"  - {example}")
    if guide.get("command"):
        lines += ["", "COMMAND", f"  {guide['command']}"]
    return "\n".join(lines)
