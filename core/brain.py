"""Brain: builds the prompt, asks the AI, runs the actions the AI asks for."""
import base64
import json
import mimetypes
import os
import re

from core import behavior, log_error, mcp, memory, personality, prompt
from providers import ask as provider_ask
from providers.openrouter import AIError
from tools import ToolError, get_root, walk_files
from tools.create_file import create_file
from tools.delete_file import delete_file
from tools.edit_file import edit_file
from tools.list_folder import list_folder
from tools.read_file import read_file
from tools.run_command import run_command
from tools.search_file import search_file
from ui import terminal

READ_KINDS = ("READ", "LIST", "SEARCH")  # safe actions, run without asking
PATH_KINDS = ("READ", "LIST", "CREATE", "EDIT", "DELETE")
MAX_ATTACH = 3            # files added to one question
MAX_TOOL_RESULT = 4000    # chars of one tool result sent back to the AI
MAX_FEEDBACK = 12000      # chars of all tool results in one round
MAX_IMAGE_BYTES = 8_000_000

# One action in the AI answer:  [[CREATE: path]] ... [[END]]  or  [[READ: path]]
# MCP uses the same body shape:  [[MCP: server.tool]] {json} [[END]]
ACTION_RE = re.compile(
    r"\[\[(CREATE|EDIT|MCP):[ \t]*([^\n]+?)[ \t]*\]\][ \t]*\n(.*?)\n?[ \t]*\[\[END\]\]"
    r"|\[\[(READ|LIST|SEARCH|DELETE|RUN):[ \t]*([^\n]+?)[ \t]*\]\]",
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
            kind, arg, body = m.group(1), m.group(2), m.group(3)
            body = extract_code(body) if kind == "MCP" else strip_fence(body)
        else:
            kind, arg, body = m.group(4), m.group(5), ""
        arg = arg.strip()
        if kind in PATH_KINDS:
            arg = arg.strip("`'\"")
        elif kind == "MCP":
            arg = arg.strip("`'\" ")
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


def mcp_action(name, body, config=None):
    """Run one MCP tool action. The body must be a JSON object."""
    try:
        arguments = json.loads(body) if str(body or "").strip() else {}
    except ValueError as error:
        return f"Error: MCP arguments are not valid JSON: {error}"
    if not isinstance(arguments, dict):
        return 'Error: MCP arguments must be a JSON object, like {"path": "a.txt"}.'
    terminal.action(f"mcp {name}")
    return mcp.call_tool(name, arguments, config)


def do_action(kind, arg, body, config=None):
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
        if kind == "CREATE":
            return create_file(arg, body)
        if kind == "EDIT":
            return edit_file(arg, body)
        if kind == "DELETE":
            return delete_file(arg)
        if kind == "RUN":
            return run_command(arg)
        if kind == "MCP":
            return mcp_action(arg, body, config)
    except (ToolError, mcp.MCPError) as error:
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


def run_actions(actions, notes, config=None):
    """Run the actions. Returns (result text, True if the AI should see it)."""
    reads = [a for a in actions if a[0] in READ_KINDS]
    todo = reads if reads else actions  # read first, then write
    if reads and len(reads) < len(actions):
        terminal.warn("The AI mixed read and write actions. Reading first.")
    results = []
    seen_reads = set()
    again = False
    for kind, arg, body in todo:
        if kind == "READ" and arg in seen_reads:
            result = f"(already read {arg} in this round, not repeated)"
        else:
            result = do_action(kind, arg, body, config) or "(empty)"
            if kind == "READ":
                seen_reads.add(arg)
        results.append(f"[{kind} {arg}]\n{short_result(result)}")
        note = f"{kind} {arg}"
        if kind == "MCP":
            note = f"MCP {arg}"
        elif kind not in READ_KINDS:
            note += " -> " + str(result).split("\n")[0][:80]
        notes.append(note)
        if kind in READ_KINDS or kind in ("RUN", "MCP"):
            again = True
    if reads and len(reads) < len(actions):
        results.append("NOTE: Your write and run actions were skipped because "
                       "you also asked to read. Read first, then send them again.")
    feedback = "\n\n".join(results)
    return short_result(feedback, MAX_FEEDBACK), again


def clean_history(history):
    """Copy of the chat history without the saved [actions: ...] note lines.

    The notes stay in memory for the user, but the AI must not see them:
    models copy the note format instead of writing a real [[MCP: ...]] action.
    """
    cleaned = []
    for item in history or []:
        if not isinstance(item, dict):
            continue
        message = dict(item)
        content = message.get("content")
        if message.get("role") == "assistant" and isinstance(content, str):
            lines = [line for line in content.splitlines()
                     if not line.lstrip().startswith("[actions:")]
            text = "\n".join(lines).strip()
            if not text:
                continue
            message["content"] = text
        cleaned.append(message)
    return cleaned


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
    mcp_limit = None
    mcp_desc_limit = None
    mcp_section = config.get("mcp")
    if isinstance(mcp_section, dict):
        try:
            mcp_limit = int(mcp_section.get("max_prompt_tools") or 0) or None
        except (TypeError, ValueError):
            mcp_limit = None
        try:
            mcp_desc_limit = int(
                mcp_section.get("prompt_description_chars") or 0) or None
        except (TypeError, ValueError):
            mcp_desc_limit = None
    system = prompt.build_system_prompt(get_root(), files, memory.load_summary(),
                                       mode=mode, agent=agent,
                                       behavior=behavior.load(),
                                       personality=personality.current(),
                                       mcp_tools=mcp.tool_specs(config),
                                       mcp_max_tools=mcp_limit,
                                       mcp_description_chars=mcp_desc_limit)
    messages = ([{"role": "system", "content": system}]
                + clean_history(history)
                + [user_message(user_content, images)])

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

        feedback, again = run_actions(actions, notes, config)
        if not again:
            break
        messages.append({"role": "assistant", "content": text})
        messages.append({"role": "user", "content": "TOOL RESULTS:\n" + feedback})
    else:
        terminal.warn("Stopped: too many steps for one question.")

    if last_text or notes:
        saved = last_text.strip() or "Done."
        memory.add_turn(history, user_text, saved,
                        config.get("max_history", 30))
