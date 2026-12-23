"""MCP phase 1: start a stdio server, handshake, list its tools."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import mcp  # noqa: E402

FAKE_SERVER = r'''
import json
import sys

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    message = json.loads(line)
    if "id" not in message:
        continue
    method = message.get("method")
    if method == "initialize":
        result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                  "serverInfo": {"name": "fake", "version": "1.0"}}
    elif method == "tools/list":
        result = {"tools": [{"name": "echo", "description": "say it"},
                            {"name": "add", "description": "add numbers"}]}
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}),
          flush=True)
'''


def write_server(folder, command=None, args=None):
    path = os.path.join(folder, "fake_server.py")
    with open(path, "w", encoding="utf-8") as f:
        f.write(FAKE_SERVER)
    config = {"servers": {"fake": {
        "command": command or sys.executable,
        "args": args if args is not None else [path],
    }}}
    config_path = os.path.join(folder, "mcp.json")
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f)
    return config_path


def main():
    with tempfile.TemporaryDirectory() as folder:
        mcp.CONFIG_FILE = write_server(folder)
        mcp.reset()
        text = "\n".join(mcp.status_lines())
        assert "fake: READY (2 tools)" in text, text
        assert "- echo" in text and "- add" in text, text
        mcp.stop_all()

        empty = os.path.join(folder, "empty.json")
        with open(empty, "w", encoding="utf-8") as f:
            json.dump({"servers": {}}, f)
        mcp.CONFIG_FILE = empty
        mcp.reset()
        text = "\n".join(mcp.status_lines())
        assert "No MCP servers configured" in text, text

        bad = write_server(folder, command="this_command_does_not_exist_xyz")
        mcp.CONFIG_FILE = bad
        mcp.reset()
        text = "\n".join(mcp.status_lines())
        assert "fake: ERROR" in text, text
        assert "command not found" in text, text
        mcp.stop_all()

    print("MCP PASS")


if __name__ == "__main__":
    main()
