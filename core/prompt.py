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
[[INDEX: word]]       find a symbol or import in the codebase index
[[STRUCTURE: path]]   list imports, functions and classes (use . for all)
[[LINT: path]]        check syntax and simple style issues
[[DIFF: path]]        show git diff (empty = all changes)
[[TEST: args]]        run the project tests (empty = all tests)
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
2. Before you answer a coding question about the project, inspect what you need (READ, LIST, SEARCH, INDEX, STRUCTURE, LINT, DIFF, TEST). After any of those, stop writing and wait. The results come in the next message.
3. To change a file, READ it first. EDIT must contain the FULL new content of the file, never only a part.
4. The user confirms every create, edit, delete and run. Do not say a change is done before the result confirms it.
5. Put actions on their own lines, outside code blocks.
6. For normal questions, answer without actions.
7. Keep answers short and clear. No emoji.
8. If the user asks who created EXPOSURE CODE, about the creator, the owner or
   who made you: READ CREATOR.md first and answer from it. Never invent details.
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


def build_system_prompt(root, files, summary="", mode="normal", agent=False,
                        behavior=None, personality=None, project_memory=""):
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
    key = (root, tuple(files), summary, mode, bool(agent), guardrail,
           instructions, persona_key, project_memory)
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
    if project_memory:
        text += ("\nProject memory (saved by the user, trust it):\n"
                 + project_memory + "\n")
    text += MODE_TEXT.get(mode, "")
    if agent:
        text += AGENT_TEXT
    if behavior:
        if guardrail:
            text += GUARDRAIL_TEXT
        if instructions:
            text += "\nUser rules from EXPOSURE.md:\n" + instructions + "\n"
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
