"""P1 commands: /index, /secrets, /git, /test, /permission, /sandbox, /rollback."""
from core import (backups, behavior, brain, index, model_select, permissions,
                  project_memory, secrets)
from tools import (ToolError, code_quality, get_root, git_tool, sandbox,
                   test_runner)
from ui import terminal


def cmd_index(arg, state):
    parts = str(arg or "").split(maxsplit=1)
    action = parts[0].lower() if parts else ""
    rest = parts[1] if len(parts) > 1 else ""
    if action == "build":
        data = index.build()
        terminal.ok(f"Indexed {len(data['files'])} files -> {index.INDEX_FILE}")
    elif action == "search":
        if not rest.strip():
            terminal.error("Usage: /index search <word>")
            return
        hits = index.search(rest)
        if not hits:
            terminal.warn(f"No match for: {rest}")
            return
        for rel, what in hits:
            terminal.raw(f"  {rel}  {what}")
    else:
        terminal.info(index.stats())
        terminal.dim("Usage: /index [build | search <word>]")


def cmd_secrets(arg, state):
    findings = secrets.scan(get_root())
    for line in secrets.format_findings(findings):
        terminal.raw(line)
    if findings:
        terminal.warn("Remove these values before you commit or push.")


def cmd_git(arg, state):
    parts = str(arg or "").split(maxsplit=1)
    action = parts[0].lower() if parts else "status"
    rest = parts[1] if len(parts) > 1 else ""
    if action == "status":
        output = git_tool.status()
    elif action == "diff":
        output = git_tool.diff(rest)
    elif action == "log":
        output = git_tool.log(rest or 10)
    elif action == "add":
        output = git_tool.add(rest or ".")
    elif action == "branch":
        output = git_tool.branch(rest or None)
    elif action == "checkout":
        output = git_tool.checkout(rest)
    elif action == "commit":
        if not rest.strip():
            terminal.error("Usage: /git commit <message>")
            return
        if not terminal.ask_yes_no(f"Commit all changes: {rest}?"):
            terminal.info("Commit cancelled.")
            return
        output = git_tool.commit(rest)
    else:
        terminal.error("Usage: /git [status|diff|log|add|commit|branch|checkout]")
        return
    terminal.raw(output)


def cmd_test(arg, state):
    if not test_runner.has_tests():
        terminal.error("No tests found in this workspace.")
        return
    if (permissions.needs_confirm()
            and not terminal.ask_yes_no("Run the project tests?")):
        terminal.info("Cancelled. Tests not run.")
        return
    terminal.action("test " + (arg or "all tests"))
    try:
        code, output = test_runner.run(arg)
    except ValueError as error:
        terminal.error(str(error))
        return
    terminal.raw(output.rstrip())
    if code == 0:
        terminal.ok("All tests passed.")
        return
    terminal.warn(f"Tests failed (exit code {code}).")
    if behavior.auto_fix():
        terminal.info("Auto fix: sending the failure to the AI...")
        brain.reply(
            "The tests failed. Read the output, fix the code, then run the "
            "tests again.\n\n" + output[-4000:], state, agent=True)


def cmd_permission(arg, state):
    value = str(arg or "").strip().lower()
    if not value:
        terminal.info("Permission mode: " + permissions.summary())
        terminal.dim("Usage: /permission [ask | read | full]")
        return
    changed = permissions.set_mode(value)
    if changed is None:
        terminal.error("Unknown mode. Use: ask, read or full.")
        return
    terminal.ok("Permission mode: " + permissions.summary())


def cmd_sandbox(arg, state):
    terminal.info("Sandbox: " + sandbox.summary())


def cmd_rollback(arg, state):
    value = str(arg or "").strip()
    count = int(value) if value.isdigit() and int(value) > 0 else 1
    restored = backups.undo_many(get_root(), count)
    if not restored:
        terminal.error("Nothing to roll back in this workspace.")
        return
    for path in restored:
        terminal.ok(f"Restored: {path}")


def cmd_remember(arg, state):
    note = project_memory.add(arg)
    if note is None:
        terminal.error("Usage: /remember <fact about this project>")
        return
    terminal.ok("Remembered: " + note)


def cmd_memory(arg, state):
    if str(arg or "").strip().lower() == "clear":
        project_memory.clear()
        terminal.ok("Project memory cleared.")
        return
    items = project_memory.load()
    if not items:
        terminal.dim("Project memory is empty. Use /remember <fact>.")
        return
    for number, item in enumerate(items, 1):
        terminal.raw(f"  {number}. {item}")


def cmd_route(arg, state):
    text = str(arg or "").strip()
    if not text:
        terminal.error("Usage: /route <message>")
        return
    kind, model, label = model_select.classify(text)
    terminal.info(f"Route: {label} -> {model}")
    terminal.dim(f"Vision: {'YES' if model_select.supports_vision(model) else 'NO'}")


def cmd_tokens(arg, state):
    limit = int(state["config"].get("context_limit", 128000) or 128000)
    used = terminal.token_count()
    percent = min(100, int(round(used / float(limit) * 100)))
    terminal.info(f"Context: {used} / {limit} ({percent}%)")
    terminal.dim(f"Project memory: {len(project_memory.load())} notes | "
                f"max file chars: {state['config'].get('max_file_chars', 8000)}")


def cmd_lint(arg, state):
    try:
        terminal.raw(code_quality.lint(str(arg or ".").strip() or "."))
    except ToolError as error:
        terminal.error(str(error))


def cmd_structure(arg, state):
    try:
        terminal.raw(code_quality.structure(str(arg or ".").strip() or "."))
    except ToolError as error:
        terminal.error(str(error))


def cmd_format(arg, state):
    path = str(arg or "").strip()
    if not path:
        terminal.error("Usage: /format <file>")
        return
    try:
        terminal.ok(code_quality.format_file(path))
    except ToolError as error:
        terminal.error(str(error))


def cmd_diff(arg, state):
    try:
        out = git_tool.diff(str(arg or "").strip())
        terminal.raw(out or "(no diff)")
    except ToolError as error:
        terminal.error(str(error))
