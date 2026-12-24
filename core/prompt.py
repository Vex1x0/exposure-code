"""System prompt for the AI. It explains the action format."""
import platform

_CACHE = {}  # (root, files, summary, mode, agent) -> prompt text
_CACHE_MAX = 8

SYSTEM_TEXT = """You are EXPOSURE CODE, a coding assistant that runs inside the user's terminal.
System: {system}
Project folder: {root}

Project files:
{tree}

You can use actions to work with the project. Write each action in this exact format:

[[READ: path]]        read a file
[[LIST: path]]        list a folder (use . for the project folder)
[[SEARCH: text]]      search text in all project files
[[CREATE: path]]
full file content here
[[END]]
[[EDIT: path]]
full NEW file content here
[[END]]
[[DELETE: path]]      delete a file
[[RUN: command]]      run a shell command

Rules:
1. Paths are relative to the project folder.
2. Before you answer a coding question about the project, READ the files you need. After READ, LIST or SEARCH, stop writing and wait. The results come in the next message.
3. To change a file, READ it first. EDIT must contain the FULL new content of the file, never only a part.
4. The user confirms every create, edit, delete and run. Do not say a change is done before the result confirms it.
5. Put actions on their own lines, outside code blocks.
6. For normal questions, answer without actions.
7. Keep answers short and clear. No emoji.
8. If the user asks who created EXPOSURE CODE, about the creator, the owner or
   who made you: READ CREATOR.md first and answer from it. Never invent details.
9. Only these exact double-bracket actions do anything. Text like
   [actions: ...], "MCP read_file" or a JSON object by itself is NOT an action.
   Never copy notes from earlier messages; write a fresh action block.
"""


MODE_TEXT = {
    "thinking": ("\nMode: THINKING. Before the answer, write a short numbered plan "
                 "(step by step). Then do the work and answer.\n"),
    "fast": ("\nMode: FAST. Answer in 1 to 3 short sentences. No long plan, "
             "no extra explanation.\n"),
}

AGENT_TEXT = ("\nAgent mode: you are working alone on a task. Plan first, then "
              "READ the files you need, make EDIT/CREATE changes, and RUN the "
              "test command. If a test fails, read the error and fix it.\n")

GUARDRAIL_TEXT = (
    "\nGuardrail: stay inside the project folder. Never read, write or delete "
    ".env or other secret files. Do not run destructive commands (mass "
    "delete, format, shutdown). Warn the user before a risky action.\n")

MCP_TEXT = (
    "\nMCP tools come from external servers and are real tools like READ or "
    "RUN. When the user's request matches one, call it yourself right away: "
    "never tell the user to run /mcp or /mcp call. The app asks the user y/n "
    "before each call. To call a tool, write exactly:\n"
    "[[MCP: server.tool]]\n"
    "{\"argument\": \"value\"}\n"
    "[[END]]\n"
    "The middle line is one JSON object with the arguments ({} when there are "
    "none), using the parameter names in the list. Tool names are exact "
    "(underscores, no spaces). A line like [actions: ...] does nothing; always "
    "write a fresh [[MCP: server.tool]] block. After an MCP call, stop and wait: "
    "the result comes in the next message, then continue or answer.\n"
    "Available MCP tools:\n"
)
MCP_MAX_TOOLS = 60
MCP_DESCRIPTION_CHARS = 140


def _mcp_params(schema):
    """Short parameter list from a JSON schema: path: string, recursive: boolean."""
    if not isinstance(schema, dict):
        return ""
    props = schema.get("properties")
    if not isinstance(props, dict):
        return ""
    required = schema.get("required")
    required = required if isinstance(required, list) else []
    parts = []
    for key, value in props.items():
        value = value if isinstance(value, dict) else {}
        kind = value.get("type", "any")
        if isinstance(kind, list):
            kind = "|".join(str(item) for item in kind)
        bits = str(kind)
        if key in required:
            bits += ", required"
        parts.append(f"{key}: {bits}")
    return ", ".join(parts)


def mcp_prompt(mcp_tools, max_tools=MCP_MAX_TOOLS,
               description_chars=MCP_DESCRIPTION_CHARS):
    """Text block listing MCP tools, or '' when there are none."""
    tools = [tool for tool in (mcp_tools or []) if tool.get("full")]
    if not tools:
        return ""
    try:
        cap = max(1, int(max_tools))
    except (TypeError, ValueError):
        cap = MCP_MAX_TOOLS
    try:
        desc_limit = max(10, int(description_chars))
    except (TypeError, ValueError):
        desc_limit = MCP_DESCRIPTION_CHARS
    lines = [MCP_TEXT]
    for tool in tools[:cap]:
        description = " ".join(str(tool.get("description") or "").split())
        if len(description) > desc_limit:
            description = description[:desc_limit - 3] + "..."
        params = _mcp_params(tool.get("input_schema"))
        line = f"- {tool['full']}({params})"
        if description:
            line += f": {description}"
        lines.append(line + "\n")
    if len(tools) > cap:
        lines.append(f"... and {len(tools) - cap} more MCP tools\n")
    return "".join(lines)


def build_system_prompt(root, files, summary="", mode="normal", agent=False,
                        behavior=None, personality=None, mcp_tools=None,
                        mcp_max_tools=None, mcp_description_chars=None):
    """Make the system prompt with the file list, old chat notes, EXPOSURE.md
    and the selected personality.

    The result is cached: the same project, file list and mode reuse the
    same prompt text instead of rebuilding it for every message.
    """
    behavior = behavior or {}
    personality = personality or {}
    instructions = str(behavior.get("instructions") or "").strip()
    guardrail = bool(behavior.get("guardrail", True))
    persona_key = (str(personality.get("key") or ""),
                   str(personality.get("text") or ""))
    mcp_text = mcp_prompt(mcp_tools,
                          mcp_max_tools or MCP_MAX_TOOLS,
                          mcp_description_chars or MCP_DESCRIPTION_CHARS)
    key = (root, tuple(files), summary, mode, bool(agent), guardrail,
           instructions, persona_key, mcp_text)
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    if files:
        tree = "\n".join(files[:150])
        if len(files) > 150:
            tree += f"\n... and {len(files) - 150} more files"
    else:
        tree = "(no files yet)"
    text = SYSTEM_TEXT.format(system=platform.system(), root=root, tree=tree)
    if summary:
        text += "\nEarlier in this chat (short notes):\n" + summary + "\n"
    text += MODE_TEXT.get(mode, "")
    if agent:
        text += AGENT_TEXT
    if behavior:
        if guardrail:
            text += GUARDRAIL_TEXT
        if instructions:
            text += "\nUser rules from EXPOSURE.md:\n" + instructions + "\n"
    if mcp_text:
        text += mcp_text
        if agent:
            text += ("In agent mode, chain MCP tool calls when the task needs "
                     "a scanner or external tool. Each call is confirmed.\n")
    persona_text = str(personality.get("text") or "").strip()
    if persona_text:
        name = str(personality.get("name") or personality.get("key") or "")
        text += ("\nPersonality: " + name + "\n"
                 "Keep this tone and follow these rules:\n"
                 + persona_text + "\n")
    if len(_CACHE) >= _CACHE_MAX:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[key] = text
    return text
