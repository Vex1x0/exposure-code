"""MCP client (Model Context Protocol), phase 1: stdio servers + tool list.

A server is a local command that speaks JSON-RPC over stdin/stdout. This
module starts it, does the initialize handshake and asks for its tools.
Nothing is called automatically, and env values are never printed.
"""
import json
import os
import queue
import shutil
import subprocess
import threading
import time

from core import BASE_DIR, log_error

CONFIG_FILE = os.path.join(BASE_DIR, "mcp.json")
PROTOCOL_VERSION = "2024-11-05"
TIMEOUT = 20  # seconds for one JSON-RPC answer


class MCPError(Exception):
    """A server could not start or did not answer."""


class MCPServer:
    """One stdio MCP server process."""

    def __init__(self, name, spec):
        self.name = str(name)
        self.spec = dict(spec or {})
        self.process = None
        self.tools = []
        self.error = ""
        self._queue = queue.Queue()
        self._next_id = 0
        self._lock = threading.Lock()
        self._reader = None
        self._stderr = None

    # ---- process -------------------------------------------------------

    def _command(self):
        command = str(self.spec.get("command") or "").strip()
        if not command:
            raise MCPError("missing command")
        args = [str(item) for item in (self.spec.get("args") or [])]
        found = shutil.which(command)
        if found is None:
            raise MCPError(f"command not found: {command}")
        if os.name == "nt" and found.lower().endswith((".cmd", ".bat")):
            return ["cmd.exe", "/c", found] + args
        return [found] + args

    def start(self):
        """Start the process once. Raises MCPError on failure."""
        if self.process is not None and self.process.poll() is None:
            return
        if self.error:
            raise MCPError(self.error)
        try:
            command = self._command()
        except MCPError as error:
            self.error = str(error)
            raise
        env = os.environ.copy()
        for key, value in (self.spec.get("env") or {}).items():
            env[str(key)] = str(value)
        try:
            self.process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True, encoding="utf-8",
                errors="replace", bufsize=1, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as error:
            self.error = f"cannot start: {error}"
            raise MCPError(self.error)
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()
        self._stderr = threading.Thread(target=self._drain_stderr, daemon=True)
        self._stderr.start()
        try:
            self.request("initialize", {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "exposure-code", "version": "1.0"},
            })
            self.notify("notifications/initialized")
            result = self.request("tools/list", {})
        except MCPError as error:
            self.error = str(error)
            self.stop()
            raise
        self.tools = [str(tool.get("name"))
                      for tool in (result.get("tools") or [])
                      if isinstance(tool, dict) and tool.get("name")]

    def _read_loop(self):
        stream = self.process.stdout if self.process else None
        if stream is None:
            return
        for line in stream:
            line = line.strip()
            if not line:
                continue
            try:
                self._queue.put(json.loads(line))
            except ValueError:
                continue

    def _drain_stderr(self):
        """Read stderr so the server never blocks. Content is not shown."""
        stream = self.process.stderr if self.process else None
        if stream is None:
            return
        try:
            for _line in stream:
                pass
        except Exception:
            pass

    def _send(self, payload):
        if self.process is None or self.process.stdin is None:
            raise MCPError("server is not running")
        try:
            self.process.stdin.write(json.dumps(payload) + "\n")
            self.process.stdin.flush()
        except (OSError, ValueError) as error:
            raise MCPError(f"cannot write to server: {error}")

    def notify(self, method, params=None):
        self._send({"jsonrpc": "2.0", "method": method,
                    "params": params or {}})

    def request(self, method, params=None, timeout=TIMEOUT):
        with self._lock:
            self._next_id += 1
            request_id = self._next_id
            self._send({"jsonrpc": "2.0", "id": request_id,
                        "method": method, "params": params or {}})
            deadline = time.time() + timeout
            while True:
                left = deadline - time.time()
                if left <= 0:
                    raise MCPError(f"timeout waiting for {method}")
                try:
                    message = self._queue.get(timeout=left)
                except queue.Empty:
                    raise MCPError(f"timeout waiting for {method}")
                if message.get("id") != request_id:
                    continue  # notification or another answer
                if message.get("error"):
                    raise MCPError(str(message["error"])[:160])
                return message.get("result") or {}

    def stop(self):
        process, self.process = self.process, None
        if process is None:
            return
        try:
            if process.stdin:
                process.stdin.close()
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
        except Exception as error:
            log_error("mcp stop", error)


class MCPManager:
    """Keeps the configured servers for one app session."""

    def __init__(self):
        self.servers = {}
        self.config_error = ""

    def load_servers(self):
        """Read mcp.json. Missing file means no servers."""
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            self.config_error = ""
            return {}
        except Exception as error:
            self.config_error = f"cannot read mcp.json: {error}"
            return {}
        if not isinstance(data, dict):
            self.config_error = "mcp.json must be a JSON object"
            return {}
        servers = data.get("servers") or data.get("mcpServers") or {}
        if not isinstance(servers, dict):
            self.config_error = "mcp.json servers must be an object"
            return {}
        self.config_error = ""
        return servers

    def get(self, name, spec):
        server = self.servers.get(name)
        if server is None or server.spec != spec:
            if server is not None:
                server.stop()
            server = MCPServer(name, spec)
            self.servers[name] = server
        return server

    def status_lines(self):
        """Short status for /mcp. No commands, args or env are printed."""
        servers = self.load_servers()
        if self.config_error:
            return ["MCP: " + self.config_error]
        if not servers:
            return ["No MCP servers configured. Copy mcp.json.example to "
                    "mcp.json and add one."]
        lines = ["MCP servers:"]
        for name, spec in servers.items():
            if not isinstance(spec, dict):
                lines.append(f"  {name}: ERROR - config must be an object")
                continue
            if spec.get("enabled", True) is False:
                lines.append(f"  {name}: OFF")
                continue
            server = self.get(str(name), spec)
            try:
                server.start()
            except MCPError:
                pass
            if server.error:
                lines.append(f"  {name}: ERROR - {server.error}")
                continue
            lines.append(f"  {name}: READY ({len(server.tools)} tools)")
            for tool in server.tools:
                lines.append(f"    - {tool}")
        return lines

    def stop_one(self, name):
        server = self.servers.pop(str(name), None)
        if server is not None:
            server.stop()
        return server is not None

    def tools_for(self, name):
        """Discover tools for one enabled server. Never calls a tool."""
        servers = self.load_servers()
        if self.config_error:
            raise MCPError(self.config_error)
        spec = servers.get(name)
        if not isinstance(spec, dict):
            raise MCPError(f"unknown MCP server: {name}")
        if spec.get("enabled", True) is False:
            return []
        server = self.get(str(name), spec)
        server.start()
        if server.error:
            raise MCPError(server.error)
        return list(server.tools)

    def stop_all(self):
        for server in list(self.servers.values()):
            server.stop()
        self.servers.clear()

    def reset(self):
        self.stop_all()


_manager = None


def manager():
    global _manager
    if _manager is None:
        _manager = MCPManager()
    return _manager


def status_lines():
    return manager().status_lines()


def stop_all():
    if _manager is not None:
        _manager.stop_all()


def reset():
    if _manager is not None:
        _manager.reset()


def stop_one(name):
    if _manager is not None:
        return _manager.stop_one(name)
    return False


def tools_for(name):
    """Discovery only: list tools of one configured server."""
    return manager().tools_for(name)


def set_enabled(name, enabled):
    """Turn one configured server on or off in mcp.json (no values printed)."""
    name = str(name or "").strip()
    if not name:
        raise MCPError("Usage: /mcp enable|disable <name>")
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise MCPError("No mcp.json configured.")
    except (OSError, ValueError) as error:
        raise MCPError(f"cannot read mcp.json: {error}")
    if not isinstance(data, dict):
        raise MCPError("mcp.json must be a JSON object")
    servers = data.get("servers") or data.get("mcpServers")
    if not isinstance(servers, dict) or name not in servers:
        raise MCPError(f"unknown MCP server: {name}")
    spec = servers[name]
    if not isinstance(spec, dict):
        raise MCPError(f"bad config for {name}: expected an object")
    spec["enabled"] = bool(enabled)
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
    except OSError as error:
        raise MCPError(f"cannot write mcp.json: {error}")
    stop_one(name)
    return f"{name}: {'ON' if enabled else 'OFF'}"


__all__ = ["CONFIG_FILE", "MCPError", "MCPManager", "MCPServer", "manager",
           "reset", "set_enabled", "status_lines", "stop_all", "stop_one",
           "tools_for"]
