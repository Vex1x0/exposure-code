"""Small dependency-free MCP server that ships with EXPOSURE CODE.

It speaks newline-delimited JSON-RPC over stdio, so the app can show MCP
working out of the box without Node, HexStrike or any other server.

Tools: echo, add, current_time, system_info.
Run by the app through config.json:

    "demo": {
      "command": "{python}",
      "args": ["{root}/mcp_servers/demo_server.py"],
      "enabled": true,
      "timeout": 30
    }
"""
import json
import os
import platform
import sys
from datetime import datetime

PROTOCOL_VERSION = "2025-03-26"
SERVER_INFO = {"name": "exposure-demo", "version": "1.0.0"}

TOOLS = [
    {
        "name": "echo",
        "description": "Echo the given text back (MCP demo tool).",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "add",
        "description": "Add two numbers and return the sum.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "a": {"type": "number"},
                "b": {"type": "number"},
            },
            "required": ["a", "b"],
        },
    },
    {
        "name": "current_time",
        "description": "Return the current local date and time.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "system_info",
        "description": "Return OS, Python version and server folder.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _reconfigure_stdio():
    """Always use UTF-8, even on a Windows console with a legacy code page."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _send(message):
    sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _result(msg_id, result):
    _send({"jsonrpc": "2.0", "id": msg_id, "result": result})


def _error(msg_id, code, message):
    _send({"jsonrpc": "2.0", "id": msg_id,
           "error": {"code": code, "message": str(message)}})


def _text_result(text, is_error=False):
    result = {"content": [{"type": "text", "text": str(text)}]}
    if is_error:
        result["isError"] = True
    return result


def _number(value):
    if isinstance(value, bool):
        raise ValueError("a boolean is not a number")
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(text)
        except ValueError:
            return float(text)
    raise ValueError("not a number")


def _call_tool(name, arguments):
    args = arguments if isinstance(arguments, dict) else {}
    if name == "echo":
        if "text" not in args:
            return _text_result("Missing argument: text", True)
        return _text_result(str(args.get("text", "")))
    if name == "add":
        missing = [key for key in ("a", "b") if key not in args]
        if missing:
            return _text_result("Missing argument: " + ", ".join(missing), True)
        try:
            left = _number(args.get("a"))
            right = _number(args.get("b"))
        except (TypeError, ValueError) as error:
            return _text_result(f"Both a and b must be numbers ({error}).", True)
        total = left + right
        if isinstance(total, float) and total.is_integer():
            total = int(total)
        return _text_result(f"{left} + {right} = {total}")
    if name == "current_time":
        return _text_result(datetime.now().astimezone().isoformat(
            timespec="seconds"))
    if name == "system_info":
        lines = [
            f"OS: {platform.system()} {platform.release()}",
            f"Python: {platform.python_version()}",
            f"Folder: {os.getcwd()}",
        ]
        return _text_result("\n".join(lines))
    return _text_result(f"Unknown tool: {name}", True)


def _handle(message):
    if not isinstance(message, dict):
        return
    msg_id = message.get("id")
    method = message.get("method")
    if msg_id is None:
        return  # notification (notifications/initialized, cancelled, ...)
    if method == "initialize":
        _result(msg_id, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        })
    elif method == "ping":
        _result(msg_id, {})
    elif method == "tools/list":
        _result(msg_id, {"tools": TOOLS})
    elif method == "tools/call":
        params = message.get("params")
        params = params if isinstance(params, dict) else {}
        name = params.get("name")
        if not isinstance(name, str) or not name:
            _error(msg_id, -32602, "tools/call needs a tool name")
            return
        _result(msg_id, _call_tool(name, params.get("arguments")))
    elif method in ("resources/list", "prompts/list"):
        key = "resources" if method.startswith("resources") else "prompts"
        _result(msg_id, {key: []})
    else:
        _error(msg_id, -32601, f"Method not found: {method}")


def main():
    _reconfigure_stdio()
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            sys.stderr.write("demo_server: invalid JSON ignored\n")
            sys.stderr.flush()
            continue
        try:
            if isinstance(message, list):
                for item in message:
                    _handle(item)
            else:
                _handle(message)
        except Exception as error:  # keep serving even after a bad request
            sys.stderr.write(f"demo_server: request failed: {error}\n")
            sys.stderr.flush()
            msg_id = message.get("id") if isinstance(message, dict) else None
            if msg_id is not None:
                _error(msg_id, -32603, str(error))


if __name__ == "__main__":
    main()
