"""MCP client: connect to Model Context Protocol servers and call their tools.

Configure servers in config.json:

    "mcp": {
      "servers": {
        "filesystem": {
          "command": "npx",
          "args": ["-y", "@modelcontextprotocol/server-filesystem", "."],
          "env": {},
          "enabled": true,
          "timeout": 30
        },
        "remote": {
          "url": "http://localhost:3001/mcp",
          "headers": {"Authorization": "Bearer ..."},
          "enabled": true
        }
      }
    }

A server with "command" uses stdio. A server with "url" uses Streamable HTTP.
In command, args, cwd and env values, {python} is the current Python
interpreter and {root} is the app folder (where config.json lives).
Tools are shown to the AI as: server.tool
"""
import atexit
import collections
import difflib
import json
import os
import queue
import re
import shlex
import subprocess
import sys
import threading

import requests

from core import BASE_DIR, behavior, log_error
from ui import terminal

PROTOCOL_VERSION = "2025-03-26"
CLIENT_NAME = "exposure-code"
CLIENT_VERSION = "1.0.0"
DEFAULT_TIMEOUT = 30
MAX_LIST_PAGES = 20


class MCPError(Exception):
    """A normal MCP problem (server down, bad tool, bad JSON). Shown to the user."""


def _expand_placeholders(value):
    """{python} -> current interpreter, {root} -> the app folder."""
    text = str(value)
    if "{" not in text:
        return text
    return (text.replace("{python}", sys.executable)
            .replace("{root}", BASE_DIR))


def _format_result(result):
    """Text from an MCP tools/call result."""
    if not isinstance(result, dict):
        return str(result) if result is not None else "(empty result)"
    parts = []
    content = result.get("content")
    if isinstance(content, list):
        for item in content:
            if not isinstance(item, dict):
                parts.append(str(item))
                continue
            kind = item.get("type")
            if kind == "text":
                parts.append(str(item.get("text") or ""))
            elif kind == "image":
                parts.append(f"[image returned: {item.get('mimeType') or 'image'}]")
            elif kind == "audio":
                parts.append(f"[audio returned: {item.get('mimeType') or 'audio'}]")
            elif kind == "resource":
                resource = item.get("resource") or {}
                text = resource.get("text") if isinstance(resource, dict) else None
                if text is not None:
                    parts.append(str(text))
                else:
                    uri = resource.get("uri") if isinstance(resource, dict) else "?"
                    parts.append(f"[resource: {uri}]")
            elif kind == "resource_link":
                parts.append(f"[resource link: {item.get('uri') or '?'}]")
            else:
                parts.append(json.dumps(item, ensure_ascii=False))
    text = "\n".join(part for part in parts if part != "")
    if not text and result.get("structuredContent") is not None:
        try:
            text = json.dumps(result["structuredContent"], ensure_ascii=False)
        except (TypeError, ValueError):
            text = str(result["structuredContent"])
    if result.get("isError"):
        text = "Error: " + (text or "the MCP tool failed")
    return text.rstrip() or "(empty result)"


class _StdioTransport:
    """Newline-delimited JSON-RPC over a child process stdin/stdout."""

    def __init__(self, spec):
        command = spec.get("command")
        args = spec.get("args") or []
        if not isinstance(command, str) or not command.strip():
            raise MCPError("no command given")
        if not isinstance(args, list):
            raise MCPError("args must be a list")
        command = command.strip()
        if not args and (" " in command or "\t" in command):
            argv = shlex.split(command, posix=(os.name != "nt"))
        else:
            argv = [command] + [str(arg) for arg in args]
        self.argv = [_expand_placeholders(part) for part in argv]
        self.env = os.environ.copy()
        extra = spec.get("env")
        if isinstance(extra, dict):
            self.env.update({str(key): _expand_placeholders(value)
                             for key, value in extra.items()})
        cwd = spec.get("cwd")
        if cwd:
            cwd = os.path.abspath(os.path.expanduser(
                _expand_placeholders(cwd)))
        else:
            try:
                from tools import get_root
                cwd = get_root()
            except Exception:
                cwd = None
        self.cwd = cwd
        self.proc = None
        self._next_id = 0
        self._pending = {}  # json-rpc id -> Queue
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._stderr_tail = collections.deque(maxlen=20)

    def start(self):
        options = {}
        if os.name == "nt":
            options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self.proc = subprocess.Popen(
                self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True, encoding="utf-8",
                errors="replace", bufsize=1, env=self.env, cwd=self.cwd,
                **options)
        except OSError as error:
            raise MCPError(f"cannot start '{self.argv[0]}': {error}")
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()

    def _read_stderr(self):
        proc = self.proc
        if proc is None or proc.stderr is None:
            return
        for line in proc.stderr:
            line = line.strip()
            if line:
                self._stderr_tail.append(line)

    def _fail_pending(self, reason):
        with self._lock:
            queues = list(self._pending.values())
            self._pending.clear()
        for item in queues:
            item.put({"__closed__": reason})

    def _read_stdout(self):
        proc = self.proc
        if proc is None or proc.stdout is None:
            return
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                continue  # some servers print logs on stdout
            if not isinstance(message, dict):
                continue
            msg_id = message.get("id")
            if msg_id is not None and ("result" in message or "error" in message):
                with self._lock:
                    waiter = self._pending.pop(msg_id, None)
                if waiter is not None:
                    waiter.put(message)
            elif msg_id is not None and "method" in message:
                # A server-to-client request. Answer ping; refuse the rest.
                if message.get("method") == "ping":
                    self._write({"jsonrpc": "2.0", "id": msg_id, "result": {}})
                else:
                    self._write({"jsonrpc": "2.0", "id": msg_id,
                                 "error": {"code": -32601,
                                           "message": "Method not supported"}})
        self._fail_pending(self._exit_reason())

    def _exit_reason(self):
        tail = " | ".join(list(self._stderr_tail)[-3:])
        reason = "MCP server closed the connection"
        if tail:
            reason += f" ({tail[:200]})"
        return reason

    def _write(self, message):
        proc = self.proc
        if proc is None or proc.stdin is None:
            raise MCPError("MCP server is not running")
        with self._write_lock:
            try:
                proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
                proc.stdin.flush()
            except (OSError, ValueError) as error:
                raise MCPError(f"cannot write to MCP server: {error}")

    def _new_id(self):
        with self._lock:
            self._next_id += 1
            return self._next_id

    def request(self, method, params=None, timeout=DEFAULT_TIMEOUT):
        if self.proc is None or self.proc.poll() is not None:
            raise MCPError(self._exit_reason())
        msg_id = self._new_id()
        waiter = queue.Queue()
        with self._lock:
            self._pending[msg_id] = waiter
        try:
            self._write({"jsonrpc": "2.0", "id": msg_id, "method": method,
                         "params": params or {}})
            try:
                message = waiter.get(timeout=timeout)
            except queue.Empty:
                raise MCPError(f"timed out after {timeout}s on {method}")
        finally:
            with self._lock:
                self._pending.pop(msg_id, None)
        if "__closed__" in message:
            raise MCPError(str(message["__closed__"]))
        if "error" in message:
            error = message.get("error") or {}
            detail = error.get("message") if isinstance(error, dict) else str(error)
            raise MCPError(str(detail or "JSON-RPC error"))
        result = message.get("result")
        return result if isinstance(result, dict) else {}

    def notify(self, method, params=None, timeout=DEFAULT_TIMEOUT):
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self._write(message)

    def close(self):
        proc = self.proc
        self.proc = None
        if proc is None:
            return
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass
            try:
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        self._fail_pending("MCP server stopped")


class _HttpTransport:
    """MCP Streamable HTTP: JSON-RPC over POST, JSON or SSE answers."""

    def __init__(self, spec):
        url = spec.get("url")
        if not isinstance(url, str) or not url.strip():
            raise MCPError("no url given")
        self.url = url.strip()
        self.headers = {}
        extra = spec.get("headers")
        if isinstance(extra, dict):
            self.headers.update({str(key): str(value)
                                 for key, value in extra.items()})
        token = spec.get("token")
        if not token:
            token_env = spec.get("token_env")
            if isinstance(token_env, str) and token_env.strip():
                token = os.environ.get(token_env.strip(), "")
        if token:
            self.headers.setdefault("Authorization", "Bearer " + str(token))
        self.session_id = ""
        self.protocol_version = ""
        self._session = None
        self._next_id = 0
        self._lock = threading.Lock()

    def start(self):
        self._session = requests.Session()

    def _new_id(self):
        with self._lock:
            self._next_id += 1
            return self._next_id

    def _headers(self):
        headers = {"Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream"}
        headers.update(self.headers)
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if self.protocol_version:
            headers["MCP-Protocol-Version"] = self.protocol_version
        return headers

    def _read_sse(self, resp, want_id):
        for raw in resp.iter_lines(decode_unicode=True):
            if raw is None:
                continue
            line = str(raw).strip()
            if not line.startswith("data:"):
                continue
            payload = line[len("data:"):].strip()
            if not payload:
                continue
            try:
                data = json.loads(payload)
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("id") == want_id:
                return data
        raise MCPError("MCP server closed the event stream without an answer")

    def _post(self, message, timeout, expect_reply=True):
        if self._session is None:
            self._session = requests.Session()
        try:
            resp = self._session.post(self.url, json=message,
                                      headers=self._headers(), timeout=timeout)
        except requests.RequestException as error:
            raise MCPError(f"cannot reach MCP server: {error}")
        session_id = resp.headers.get("Mcp-Session-Id")
        if session_id:
            self.session_id = session_id
        if resp.status_code >= 400:
            detail = ""
            try:
                detail = resp.text.strip()[:160]
            except Exception:
                pass
            raise MCPError(f"HTTP {resp.status_code}"
                           + (f": {detail}" if detail else ""))
        if not expect_reply:
            return None
        content_type = (resp.headers.get("Content-Type") or "").lower()
        if "text/event-stream" in content_type:
            return self._read_sse(resp, message.get("id"))
        try:
            data = resp.json()
        except ValueError:
            raise MCPError("MCP server sent an invalid JSON answer")
        if isinstance(data, list):
            data = next((item for item in data if isinstance(item, dict)
                         and item.get("id") == message.get("id")), None)
        if not isinstance(data, dict):
            raise MCPError("empty answer from MCP server")
        return data

    def request(self, method, params=None, timeout=DEFAULT_TIMEOUT):
        message = {"jsonrpc": "2.0", "id": self._new_id(), "method": method,
                   "params": params or {}}
        data = self._post(message, timeout)
        if "error" in data:
            error = data.get("error") or {}
            detail = error.get("message") if isinstance(error, dict) else str(error)
            raise MCPError(str(detail or "JSON-RPC error"))
        result = data.get("result")
        return result if isinstance(result, dict) else {}

    def notify(self, method, params=None, timeout=DEFAULT_TIMEOUT):
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self._post(message, timeout, expect_reply=False)

    def close(self):
        if self._session is not None and self.session_id:
            try:
                self._session.delete(self.url, headers=self._headers(), timeout=3)
            except Exception:
                pass
        try:
            if self._session is not None:
                self._session.close()
        except Exception:
            pass
        self._session = None
        self.session_id = ""


class _Server:
    """One connected MCP server and its tool list."""

    def __init__(self, name, spec):
        self.name = name
        self.spec = dict(spec or {})
        self.tools = []
        self.capabilities = {}
        self.transport = None
        try:
            self.timeout = max(1, int(self.spec.get("timeout", DEFAULT_TIMEOUT)))
        except (TypeError, ValueError):
            self.timeout = DEFAULT_TIMEOUT

    def start(self):
        if self.spec.get("url"):
            self.transport = _HttpTransport(self.spec)
        else:
            self.transport = _StdioTransport(self.spec)
        self.transport.start()
        result = self.transport.request("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": CLIENT_NAME, "version": CLIENT_VERSION},
        }, self.timeout)
        version = result.get("protocolVersion")
        if isinstance(version, str) and version \
                and hasattr(self.transport, "protocol_version"):
            self.transport.protocol_version = version
        capabilities = result.get("capabilities")
        self.capabilities = capabilities if isinstance(capabilities, dict) else {}
        if isinstance(result.get("instructions"), str):
            self.spec["instructions"] = result["instructions"][:2000]
        self.transport.notify("notifications/initialized", {})
        try:
            self.tools = self._list_tools()
        except MCPError:
            # Servers without a tools capability (resources or prompts only)
            # are still valid; do not fail the whole connection.
            if "tools" in self.capabilities:
                raise
            self.tools = []
        return self

    def _list_tools(self):
        tools = []
        cursor = None
        for _ in range(MAX_LIST_PAGES):
            params = {"cursor": cursor} if cursor else {}
            data = self.transport.request("tools/list", params, self.timeout)
            batch = data.get("tools")
            if isinstance(batch, list):
                tools.extend(item for item in batch
                             if isinstance(item, dict) and item.get("name"))
            cursor = data.get("nextCursor")
            if not cursor:
                break
        return tools

    def call(self, tool, arguments):
        data = self.transport.request(
            "tools/call", {"name": tool, "arguments": arguments}, self.timeout)
        return _format_result(data)

    def close(self):
        if self.transport is not None:
            try:
                self.transport.close()
            except Exception:
                pass
            self.transport = None


_servers = {}       # name -> _Server
_errors = {}        # name -> error text
_loaded_key = None  # JSON of the connected specs
_lock = threading.RLock()


def server_specs(config):
    """Enabled MCP server specs from a config dict."""
    if not isinstance(config, dict):
        return {}
    section = config.get("mcp")
    if not isinstance(section, dict):
        return {}
    servers = section.get("servers")
    if not isinstance(servers, dict):
        return {}
    chosen = {}
    for name, spec in servers.items():
        name = str(name).strip()
        if not name or not isinstance(spec, dict):
            continue
        if spec.get("enabled") is False:
            continue
        chosen[name] = spec
    return chosen


def _spec_key(specs):
    try:
        return json.dumps(specs, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return repr(specs)


def _apply(specs, quiet=False):
    global _errors
    old = list(_servers.values())
    _servers.clear()
    _errors = {}
    for server in old:
        server.close()
    for name, spec in specs.items():
        server = _Server(name, spec)
        try:
            server.start()
        except Exception as error:
            server.close()
            message = str(error) or error.__class__.__name__
            _errors[name] = message
            log_error(f"mcp {name}", error)
            if not quiet:
                terminal.warn(f"MCP {name} unavailable: {terminal.cut(message, 80)}")
            continue
        _servers[name] = server
        if not quiet:
            terminal.dim(f"MCP {name}: {len(server.tools)} tools")


def connect(config=None, force=False, quiet=False):
    """Connect to the enabled servers in config. Returns {name: error}."""
    global _loaded_key
    if config is None:
        from core import load_config
        config = load_config()
    specs = server_specs(config)
    key = _spec_key(specs)
    with _lock:
        if not force and _loaded_key == key:
            return dict(_errors)
        _apply(specs, quiet=quiet)
        _loaded_key = key
    return dict(_errors)


def reload(config=None):
    """Close every server and connect again from config."""
    return connect(config, force=True)


def shutdown():
    """Close every MCP server."""
    global _loaded_key
    with _lock:
        for server in list(_servers.values()):
            server.close()
        _servers.clear()
        _loaded_key = None


atexit.register(shutdown)


def tool_specs(config=None):
    """List tools of every connected server for the system prompt."""
    connect(config)
    with _lock:
        specs = []
        for name, server in _servers.items():
            for tool in server.tools:
                schema = tool.get("inputSchema")
                if not isinstance(schema, dict):
                    schema = {}
                tool_name = str(tool.get("name"))
                specs.append({
                    "server": name,
                    "tool": tool_name,
                    "full": f"{name}.{tool_name}",
                    "description": str(tool.get("description") or "").strip(),
                    "input_schema": schema,
                })
        return specs


def _resolve(full_name):
    full_name = str(full_name or "").strip()
    for name in sorted(_servers, key=len, reverse=True):
        if full_name.startswith(name + "."):
            return _servers[name], full_name[len(name) + 1:]
    return None, ""


def _norm_name(value):
    """'nuclei scan' / 'nuclei-scan' -> 'nuclei_scan'."""
    return re.sub(r"[\s-]+", "_", str(value or "").strip().lower())


def _find_tool(server, wanted):
    """Exact tool name, or one normalized match. Returns (name, suggestions)."""
    names = [str(tool.get("name")) for tool in server.tools]
    if wanted in names:
        return wanted, []
    target = _norm_name(wanted)
    exact = [name for name in names if _norm_name(name) == target]
    if len(exact) == 1:
        return exact[0], []
    mapping = {}
    for name in names:
        mapping.setdefault(_norm_name(name), name)
    close = difflib.get_close_matches(target, list(mapping), n=3, cutoff=0.6)
    return None, [mapping[item] for item in close]


def _normalize_arguments(schema, arguments):
    """Fix loose argument keys ('additional args' -> 'additional_args')."""
    if not isinstance(schema, dict):
        return dict(arguments), []
    if schema.get("additionalProperties") is True:
        return dict(arguments), []
    props = schema.get("properties")
    if not isinstance(props, dict) or not props:
        return dict(arguments), []
    prop_names = {_norm_name(key): key for key in props}
    normalized = {}
    unknown = []
    for key, value in arguments.items():
        if key in props:
            normalized[key] = value
            continue
        match = prop_names.get(_norm_name(key))
        if match is not None and match not in normalized:
            normalized[match] = value
        else:
            unknown.append(str(key))
    return normalized, unknown


def _missing_required(schema, arguments):
    required = schema.get("required") if isinstance(schema, dict) else None
    if not isinstance(required, list):
        return []
    return [str(name) for name in required if name not in arguments]


def _schema_hint(schema):
    """'Parameters: target: string (required), severity: string.'"""
    props = schema.get("properties") if isinstance(schema, dict) else None
    if not isinstance(props, dict) or not props:
        return "It takes no parameters."
    required = schema.get("required") if isinstance(schema.get("required"), list) else []
    parts = []
    for key, value in props.items():
        value = value if isinstance(value, dict) else {}
        kind = value.get("type", "any")
        if isinstance(kind, list):
            kind = "|".join(str(item) for item in kind)
        parts.append(f"{key}: {kind}" + (" (required)" if key in required else ""))
    return "Parameters: " + ", ".join(parts) + "."


def call_tool(full_name, arguments=None, config=None):
    """Call one MCP tool as server.tool. Asks y/n first when guardrail is on."""
    connect(config)
    arguments = {} if arguments is None else arguments
    if not isinstance(arguments, dict):
        raise MCPError("MCP arguments must be one JSON object.")
    full_name = re.sub(r"\s*\.\s*", ".", str(full_name or "").strip())
    with _lock:
        server, tool_name = _resolve(full_name)
    if server is None:
        known = ", ".join(spec["full"] for spec in tool_specs(config)) or "(none)"
        failed = "; ".join(f"{name}: {error}"
                           for name, error in _errors.items())
        hint = f" Failed servers: {failed}." if failed else ""
        raise MCPError(f"Unknown MCP tool: {full_name}. "
                       f"Available: {known}.{hint}")
    names = [str(tool.get("name")) for tool in server.tools]
    resolved, suggestions = _find_tool(server, tool_name)
    if resolved is None:
        hint = ""
        if suggestions:
            hint = (" Did you mean: "
                    + ", ".join(f"{server.name}.{item}" for item in suggestions)
                    + "?")
        raise MCPError(f"MCP server {server.name} has no tool '{tool_name}'."
                       f"{hint} Available: {', '.join(names) or '(none)'}")
    tool_name = resolved
    tool = next((item for item in server.tools
                 if str(item.get("name")) == tool_name), None)
    schema = tool.get("inputSchema") if isinstance(tool, dict) else None
    arguments, unknown = _normalize_arguments(schema, arguments)
    if unknown:
        raise MCPError(f"MCP tool {server.name}.{tool_name} does not accept: "
                       f"{', '.join(unknown)}. {_schema_hint(schema)}")
    missing = _missing_required(schema, arguments)
    if missing:
        raise MCPError(f"MCP tool {server.name}.{tool_name} needs: "
                       f"{', '.join(missing)}. {_schema_hint(schema)}")
    if behavior.guardrail():
        shown = json.dumps(arguments, ensure_ascii=False)
        if len(shown) > 120:
            shown = shown[:120] + "..."
        question = f"Run MCP tool {server.name}.{tool_name} with {shown}?"
        if not terminal.ask_yes_no(question):
            terminal.info("Cancelled. MCP tool not run.")
            return "Cancelled by user. MCP tool was not run."
    try:
        return server.call(tool_name, arguments)
    except MCPError:
        raise
    except Exception as error:
        log_error(f"mcp {full_name}", error)
        raise MCPError(f"MCP tool {full_name} failed: {error}") from error


def status(config=None):
    """One row per configured server for /mcp: name, ok, error, tools."""
    connect(config)
    with _lock:
        rows = []
        for name in sorted(set(list(_servers) + list(_errors))):
            server = _servers.get(name)
            if server is not None:
                rows.append({
                    "name": name,
                    "ok": True,
                    "error": "",
                    "tools": [str(tool.get("name")) for tool in server.tools],
                })
            else:
                rows.append({
                    "name": name,
                    "ok": False,
                    "error": _errors.get(name, "failed"),
                    "tools": [],
                })
        return rows
