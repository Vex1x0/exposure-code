"""Brain: builds the prompt, asks the AI, runs the actions the AI asks for."""
import base64
import mimetypes
import os
import re

from core import (
    behavior,
    index,
    log_error,
    memory,
    permissions,
    personality,
    project_memory,
    prompt,
    token_saver,
)
from providers import ask as provider_ask
from providers.openrouter import AIError
from tools import (
    ToolError,
    code_quality,
    ensure_newline,
    get_root,
    git_tool,
    read_text,
    safe_path,
    test_runner,
    walk_files,
)
from tools.create_file import create_file
from tools.delete_file import delete_file
from tools.edit_file import edit_file
from tools.list_folder import list_folder
from tools.read_file import read_file
from tools.run_command import run_command
from tools.search_file import search_file
from ui import terminal

READ_KINDS = ("READ", "LIST", "SEARCH", "INDEX", "STRUCTURE", "LINT",
              "DIFF", "TEST")  # safe actions, run without asking
PATH_KINDS = ("READ", "LIST", "CREATE", "EDIT", "DELETE", "STRUCTURE", "LINT")
MAX_ATTACH = 3            # files added to one question
MAX_TOOL_RESULT = 4000    # chars of one tool result sent back to the AI
MAX_FEEDBACK = 12000      # chars of all tool results in one round
MAX_IMAGE_BYTES = 8_000_000

# One action in the AI answer:  [[CREATE: path]] ... [[END]]  or  [[READ: path]]
ACTION_RE = re.compile(
    r"\[\[(CREATE|EDIT):[ \t]*([^\n]+?)[ \t]*\]\][ \t]*\n(.*?)\n?[ \t]*\[\[END\]\]"
    r"|\[\[(READ|LIST|SEARCH|INDEX|STRUCTURE|LINT|DIFF|TEST|DELETE|RUN):"
    r"[ \t]*([^\n]*?)[ \t]*\]\]",
    re.S,
)


def strip_fence(text):
    """Remove a ``` code fence around the whole text."""
    lines = text.strip("\n").split("\n")
    if len(lines) >= 2 and lines[0].strip().startswith("```") \
            and lines[-1].strip() == "```":
        lines = lines[1:-1]
    return "\n".join(lines)


def extract_code(text):
    """Get the code from an AI answer (inside ``` fences if there are any)."""
    match = re.search(r"```[^\n]*\n(.*)\n```", text, re.S)
    return match.group(1) if match else text.strip("\n")


def parse_actions(reply):
    """Find all actions in the AI reply. Returns a list of (kind, arg, body)."""
    actions = []
    for m in ACTION_RE.finditer(reply):
        if m.group(1):
            kind, arg, body = m.group(1), m.group(2), strip_fence(m.group(3))
        else:
            kind, arg, body = m.group(4), m.group(5), ""
        arg = arg.strip()
        if kind in PATH_KINDS:
            arg = arg.strip("`'\"")
        actions.append((kind, arg, body))
    return actions


def strip_actions(reply):
    """Remove the action text, so only the talking part is shown."""
    text = ACTION_RE.sub("", reply)
    text = re.sub(r"```[a-z]*\s*```", "", text)  # empty fences left behind
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def image_part(path):
    """One image as an OpenAI-style part. Returns (part, reason)."""
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_IMAGE_BYTES + 1)
    except OSError as error:
        return None, str(error)[:60]
    if len(raw) > MAX_IMAGE_BYTES:
        return None, "image is too big"
    mime = mimetypes.guess_type(str(path))[0] or "image/png"
    if not mime.startswith("image/"):
        mime = "image/png"
    data = base64.b64encode(raw).decode("ascii")
    return ({"type": "image_url",
             "image_url": {"url": f"data:{mime};base64,{data}"}}, None)


def user_message(text, images=None):
    """A normal text message, or a text + image list for a vision model."""
    if not images:
        return {"role": "user", "content": text}
    parts = [{"type": "text", "text": str(text)}]
    notes = []
    for path in images:
        part, reason = image_part(path)
        if part:
            parts.append(part)
        else:
            notes.append(f"[Image not sent: {reason}]")
    if notes:
        parts[0]["text"] += "\n" + "\n".join(notes)
    return {"role": "user", "content": parts}


def generate(system, user, state, on_delta=None):
    """One question to the AI without chat history. Returns the text."""
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": user}]
    text, _model = provider_ask(messages, state["config"], on_delta)
    return text


def attach_files(user_text, files, state=None):
    """If the user names a project file, add its content to the question.

    Only relevant files are sent, long files are cut, and a file that was
    already sent in this session is not sent again in full.
    """
    by_path = {f.lower(): f for f in files}
    by_name = {}
    for f in files:
        by_name.setdefault(os.path.basename(f).lower(), f)
    found = []
    for word in re.findall(r"[\w./\\-]+", user_text):
        word = word.replace("\\", "/")
        if word.startswith("./"):
            word = word[2:]
        word = word.rstrip(".").lower()
        rel = by_path.get(word) or by_name.get(word)
        if rel and rel not in found:
            found.append(rel)
    sent = state.setdefault("sent_files", set()) if state is not None else set()
    limit = 8000
    if state is not None:
        try:
            limit = int(state.get("config", {}).get("max_file_chars", 8000))
        except (TypeError, ValueError):
            limit = 8000
    extra = ""
    for rel in found[:MAX_ATTACH]:
        if rel in sent:
            extra += f"\n\n[Already sent earlier, not repeated: {rel}]"
            continue
        try:
            content = read_file(rel, max_chars=limit)
        except ToolError:
            continue
        sent.add(rel)
        terminal.action(f"attached {rel}")
        extra += f"\n\n[Attached file: {rel}]\n{content}"
    return extra


def do_action(kind, arg, body, confirm=True):
    """Run one action. Returns a result text for the AI."""
    try:
        if kind == "READ":
            terminal.action(f"read {arg}")
            return read_file(arg)
        if kind == "LIST":
            terminal.action(f"list {arg}")
            return list_folder(arg)
        if kind == "SEARCH":
            terminal.action(f"search {arg}")
            return search_file(arg)
        if kind == "INDEX":
            terminal.action(f"index {arg}")
            if arg.strip():
                if not index.load():
                    index.build()
                hits = index.search(arg)
                if not hits:
                    return f"No index match for: {arg}"
                return "\n".join(f"{rel}: {what}" for rel, what in hits[:40])
            return index.stats()
        if kind == "STRUCTURE":
            terminal.action(f"structure {arg or '.'}")
            return code_quality.structure(arg or ".")
        if kind == "LINT":
            terminal.action(f"lint {arg or '.'}")
            return code_quality.lint(arg or ".")
        if kind == "DIFF":
            terminal.action(f"diff {arg or 'working tree'}")
            return git_tool.diff(arg) or "(no diff)"
        if kind == "TEST":
            terminal.action(f"test {arg or 'all tests'}")
            try:
                code, output = test_runner.run(arg)
            except ValueError as error:
                return str(error)
            return f"Exit code: {code}\n{output}"
        if kind == "CREATE":
            return create_file(arg, body, confirm=confirm)
        if kind == "EDIT":
            return edit_file(arg, body, confirm=confirm)
        if kind == "DELETE":
            return delete_file(arg, confirm=confirm)
        if kind == "RUN":
            return run_command(arg)
    except ToolError as error:
        terminal.error(str(error))
        return f"Error: {error}"
    except Exception as error:
        log_error(f"action {kind} {arg}", error)
        terminal.error(f"{kind} failed: {error}")
        return f"Error: {error}"
    return "Error: unknown action."


def short_result(text, limit=MAX_TOOL_RESULT):
    """Keep tool output small so one file does not fill the context."""
    text = str(text or "")
    if len(text) <= limit:
        return text
    return (text[:limit]
            + f"\n... [RESULT CUT: {len(text) - limit} more characters. "
              "Ask for one part if you need it.]")


def run_actions(actions, notes):
    """Run the actions. Returns (result text, True if the AI should see it)."""
    reads = [a for a in actions if a[0] in READ_KINDS]
    todo = reads if reads else actions  # read first, then write
    if reads and len(reads) < len(actions):
        terminal.warn("The AI mixed inspection and write actions. "
                      "Inspecting first.")
    writes = [a for a in todo if a[0] in ("CREATE", "EDIT", "DELETE")]
    multi = len(writes) > 1
    if multi:
        terminal.warn(f"{len(writes)} files will change. Review the diffs:")
        for kind, arg, body in writes:
            if kind == "DELETE":
                terminal.warn(f"delete {arg}")
                continue
            try:
                full = safe_path(arg)
                old = read_text(full) if os.path.isfile(full) else ""
            except Exception:
                old = ""
            terminal.show_diff(old, ensure_newline(body), arg)
        if (behavior.confirm_write() and permissions.needs_confirm()
                and not terminal.ask_yes_no(
                    f"Apply all {len(writes)} changes?")):
            return "Cancelled by user. No files changed.", False

    results = []
    seen_reads = set()
    again = False
    for kind, arg, body in todo:
        if kind == "READ" and arg in seen_reads:
            result = f"(already read {arg} in this round, not repeated)"
        else:
            result = do_action(kind, arg, body, confirm=not multi) or "(empty)"
            if kind == "READ":
                seen_reads.add(arg)
        results.append(f"[{kind} {arg}]\n{short_result(result)}")
        note = f"{kind} {arg}"
        if kind not in READ_KINDS:
            note += " -> " + str(result).split("\n")[0][:80]
        notes.append(note)
        if kind in READ_KINDS or kind == "RUN":
            again = True
    if reads and len(reads) < len(actions):
        results.append("NOTE: Your write and run actions were skipped because "
                       "you also asked to inspect. Inspect first, then send "
                       "them again.")
    feedback = "\n\n".join(results)
    return short_result(feedback, MAX_FEEDBACK), again


def reply(user_text: str, state: dict, mode: str = "normal", agent: bool = False,
          on_delta=None, images=None) -> None:
    """Answer one user message. The AI may read files and make changes."""
    config = state["config"]
    history = state["history"]
    streamed = []
    callback = None
    if on_delta is not None:
        def callback(piece):
            streamed.append(piece)
            on_delta(piece)

    files = list(walk_files())
    user_content = user_text + attach_files(user_text, files, state)
    system = prompt.build_system_prompt(
        get_root(), files, memory.load_summary(), mode=mode, agent=agent,
        behavior=behavior.load(), personality=personality.current(),
        project_memory=project_memory.summary())
    messages = ([{"role": "system", "content": system}]
                + history
                + [user_message(user_content, images)])
    messages = token_saver.fit(messages, int(config.get("context_limit",
                                                        128000)))

    last_text = ""
    notes = []
    for _ in range(config.get("max_rounds", 6)):
        try:
            text, _model = provider_ask(messages, config, callback)
        except AIError as error:
            log_error("ai request", error)
            text = str(error)
            low = text.lower()
            if "429" in text or "rate limit" in low or "limit" in low:
                # One short line instead of the whole provider error.
                terminal.error("LIMIT - switch brain")
            else:
                terminal.error(terminal.cut(text, 100))
            break

        shown = strip_actions(text)
        if shown:
            if streamed:
                terminal.stream_done(shown)
            else:
                terminal.ai(shown)
            last_text = shown

        actions = parse_actions(text)
        opened = len(re.findall(r"\[\[(?:CREATE|EDIT):", text))
        finished = sum(1 for a in actions if a[0] in ("CREATE", "EDIT"))
        if opened > finished:
            terminal.warn("The AI sent a CREATE/EDIT without [[END]]. "
                          "Nothing was changed for it. Ask again.")
        if not actions:
            break

        feedback, again = run_actions(actions, notes)
        if not again:
            break
        messages.append({"role": "assistant", "content": text})
        messages.append({"role": "user", "content": "TOOL RESULTS:\n" + feedback})
    else:
        terminal.warn("Stopped: too many steps for one question.")

    if last_text or notes:
        saved = last_text
        if notes:
            saved += "\n[actions: " + "; ".join(notes) + "]"
        memory.add_turn(history, user_text, saved.strip(),
                        config.get("max_history", 30))
