"""MCP: connect stdio and HTTP servers, list tools, call tools, guardrail."""
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from helpers import isolated_memory  # noqa: E402

from core import brain, mcp, prompt  # noqa: E402
from ui import terminal  # noqa: E402

SERVER_CODE = r'''
import json, sys

TOOLS = [
    {"name": "echo", "description": "Echo text back",
     "inputSchema": {"type": "object",
                     "properties": {"text": {"type": "string"}},
                     "required": ["text"]}},
    {"name": "fail", "description": "Always fails",
     "inputSchema": {"type": "object", "properties": {}}},
]


def send(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    method = msg.get("method")
    msg_id = msg.get("id")
    if msg_id is None:
        continue
    if method == "initialize":
        send({"jsonrpc": "2.0", "id": msg_id, "result": {
            "protocolVersion": "2025-03-26", "capabilities": {"tools": {}},
            "serverInfo": {"name": "fake", "version": "1"}}})
    elif method == "tools/list":
        send({"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}})
    elif method == "tools/call":
        params = msg.get("params") or {}
        if params.get("name") == "fail":
            send({"jsonrpc": "2.0", "id": msg_id, "result": {
                "content": [{"type": "text", "text": "boom"}], "isError": True}})
        else:
            text = (params.get("arguments") or {}).get("text", "")
            send({"jsonrpc": "2.0", "id": msg_id, "result": {
                "content": [{"type": "text", "text": "echo:" + str(text)}]}})
    else:
        send({"jsonrpc": "2.0", "id": msg_id,
              "error": {"code": -32601, "message": "Method not found"}})
'''


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        msg = json.loads(self.rfile.read(length) or b"{}")
        if msg.get("id") is None:
            self.send_response(202)
            self.end_headers()
            return
        method = msg.get("method")
        if method == "initialize":
            result = {"protocolVersion": "2025-03-26",
                      "capabilities": {"tools": {}},
                      "serverInfo": {"name": "web", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": [{"name": "ping", "description": "Ping",
                                 "inputSchema": {"type": "object",
                                                 "properties": {}}}]}
        elif method == "tools/call":
            result = {"content": [{"type": "text", "text": "http ok"}]}
        else:
            result = {}
        body = json.dumps({"jsonrpc": "2.0", "id": msg["id"],
                           "result": result}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Mcp-Session-Id", "test-session")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_DELETE(self):
        self.send_response(204)
        self.end_headers()


class Sink:
    def __init__(self):
        self.lines = []
        self.answers = []

    def write(self, text):
        self.lines.append(str(text))

    def ask_yes_no(self, question):
        return self.answers.pop(0) if self.answers else False


def main():
    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        server = os.path.join(folder, "fake_mcp.py")
        with open(server, "w", encoding="utf-8") as f:
            f.write(SERVER_CODE)
        sink = Sink()
        terminal.set_sink(sink)
        try:
            config = {"mcp": {"servers": {"fake": {
                "command": sys.executable, "args": [server],
                "timeout": 15, "enabled": True}}}}
            specs = mcp.tool_specs(config)
            assert sorted(s["full"] for s in specs) == ["fake.echo", "fake.fail"], specs
            echo = next(s for s in specs if s["full"] == "fake.echo")
            assert "text" in echo["input_schema"].get("properties", {}), echo

            sink.answers = [True]
            assert mcp.call_tool("fake.echo", {"text": "hi"}, config) == "echo:hi"

            sink.answers = [False]
            cancelled = mcp.call_tool("fake.echo", {"text": "hi"}, config)
            assert "Cancelled" in cancelled, cancelled

            sink.answers = [True]
            failed = mcp.call_tool("fake.fail", {}, config)
            assert failed.startswith("Error:"), failed

            try:
                mcp.call_tool("fake.nope", {}, config)
                raise AssertionError("expected MCPError")
            except mcp.MCPError as error:
                assert "no tool" in str(error), error

            # Loose names and argument keys from small models are fixed.
            sink.answers = [True]
            assert mcp.call_tool("fake. echo", {"Text": "fix"}, config) == "echo:fix"
            sink.answers = [True]
            assert mcp.call_tool("fake.echo", {" text ": "trim"}, config) == "echo:trim"
            try:
                mcp.call_tool("fake.echo", {"txt": "hi"}, config)
                raise AssertionError("expected MCPError")
            except mcp.MCPError as error:
                assert "does not accept" in str(error), error
                assert "text" in str(error), error
            try:
                mcp.call_tool("fake.echo", {}, config)
                raise AssertionError("expected MCPError")
            except mcp.MCPError as error:
                assert "needs: text" in str(error), error
            try:
                mcp.call_tool("fake.ech0", {}, config)
                raise AssertionError("expected MCPError")
            except mcp.MCPError as error:
                assert "Did you mean" in str(error) and "fake.echo" in str(error), error

            rows = mcp.status(config)
            assert rows[0]["name"] == "fake" and rows[0]["ok"], rows
            assert rows[0]["tools"] == ["echo", "fail"], rows

            block = prompt.mcp_prompt(specs)
            assert "[[MCP: server.tool]]" in block, block
            assert "fake.echo" in block and "text: string, required" in block, block
            capped = prompt.mcp_prompt(specs, 1)
            assert "fake.echo" in capped and "fake.fail" not in capped, capped
            assert "and 1 more MCP tools" in capped, capped
            short = prompt.mcp_prompt(specs, 2, 10)
            assert "Echo text back" not in short and "..." in short, short
            dirty = [
                {"role": "assistant", "content": "Done.\n[actions: MCP fake.echo]"},
                {"role": "assistant", "content": "[actions: READ a.py]"},
            ]
            assert brain.clean_history(dirty) == [
                {"role": "assistant", "content": "Done."}], brain.clean_history(dirty)
            with_mcp = prompt.build_system_prompt(folder, ["a.py"], mcp_tools=specs)
            without = prompt.build_system_prompt(folder, ["a.py"])
            assert "fake.echo" in with_mcp and "fake.echo" not in without

            reply = 'Let me check.\n[[MCP: fake.echo]]\n{"text": "yo"}\n[[END]]\n'
            actions = brain.parse_actions(reply)
            assert actions == [("MCP", "fake.echo", '{"text": "yo"}')], actions
            assert brain.strip_actions(reply) == "Let me check."
            fenced = '[[MCP: fake.echo]]\n```json\n{"text": "yo"}\n```\n[[END]]'
            assert brain.parse_actions(fenced)[0][2] == '{"text": "yo"}', fenced
            bad = brain.do_action("MCP", "fake.echo", "not json")
            assert bad.startswith("Error:") and "valid JSON" in bad, bad

            from core import router
            sink.lines.clear()
            router.route("/mcp connect", {"config": config})
            joined = "\n".join(sink.lines)
            assert "MCP servers connected" in joined and "fake.echo" in joined, joined

            # The AI calls the MCP tool by itself, no /mcp call from the user.
            from core import memory
            from tools import get_root, set_root
            workspace = os.path.join(folder, "work")
            os.makedirs(workspace)
            old_root = get_root()
            set_root(workspace)
            original_ask = brain.provider_ask
            seen = []

            def fake_ask(messages, cfg, on_delta=None):
                seen.append(messages)
                if len(seen) == 1:
                    return ('Checking.\n'
                            '[[MCP: fake.echo]]\n{"text": "auto"}\n[[END]]',
                            "fake-model")
                return "Done: echo:auto", "fake-model"

            brain.provider_ask = fake_ask
            try:
                memory.new_session("mcp test")
                state = {"config": config, "history": [
                    {"role": "assistant",
                     "content": "Old.\n[actions: MCP fake.echo]"}],
                    "sent_files": set()}
                sink.answers = [True]
                brain.reply("echo auto please", state)
            finally:
                brain.provider_ask = original_ask
                set_root(old_root)
            assert len(seen) == 2, len(seen)
            assert "fake.echo" in seen[0][0]["content"], seen[0][0]["content"][:200]
            assert all("[actions:" not in str(message.get("content"))
                       for message in seen[0][1:]), seen[0][1:]
            assert any("Old." in str(message.get("content"))
                       for message in seen[0]), seen[0]
            feedback = seen[1][-1]["content"]
            assert "TOOL RESULTS" in feedback and "echo:auto" in feedback, feedback
            assert "Done: echo:auto" in str(state["history"]), state["history"]
            assert "[actions:" not in str(
                state["history"][-1].get("content")), state["history"]

            # Bundled demo server ships in config.json and works from any
            # workspace through the {python} and {root} placeholders.
            from core import DEFAULT_CONFIG
            factory = DEFAULT_CONFIG["mcp"]["servers"]["demo"]
            assert factory["command"] == "{python}", factory
            assert factory["args"] == ["{root}/mcp_servers/demo_server.py"], factory
            demo_work = os.path.join(folder, "other-work")
            os.makedirs(demo_work, exist_ok=True)
            old_root = get_root()
            set_root(demo_work)
            try:
                demo_config = {"mcp": {"servers": {"demo": dict(factory)}}}
                demo_specs = mcp.tool_specs(demo_config)
                assert sorted(s["full"] for s in demo_specs) == [
                    "demo.add", "demo.current_time", "demo.echo",
                    "demo.system_info"], demo_specs
                sink.answers = [True]
                assert mcp.call_tool(
                    "demo.add", {"a": 2, "b": 3}, demo_config) == "2 + 3 = 5"
                sink.answers = [True]
                assert mcp.call_tool(
                    "demo.echo", {"text": "hi"}, demo_config) == "hi"
                sink.answers = [True]
                info = mcp.call_tool("demo.system_info", {}, demo_config)
                assert demo_work in info, info
            finally:
                set_root(old_root)

            http = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            threading.Thread(target=http.serve_forever, daemon=True).start()
            try:
                port = http.server_address[1]
                hconfig = {"mcp": {"servers": {"web": {
                    "url": f"http://127.0.0.1:{port}/mcp", "timeout": 10}}}}
                hspecs = mcp.tool_specs(hconfig)
                assert [s["full"] for s in hspecs] == ["web.ping"], hspecs
                sink.answers = [True]
                assert mcp.call_tool("web.ping", {}, hconfig) == "http ok"
                hrows = mcp.status(hconfig)
                assert hrows[0]["name"] == "web" and hrows[0]["ok"], hrows
                assert hrows[0]["tools"] == ["ping"], hrows
            finally:
                http.shutdown()
                http.server_close()
        finally:
            mcp.shutdown()
            terminal.set_sink(None)

    print("MCP PASS")


if __name__ == "__main__":
    main()
