# EXPOSURE CODE

Terminal AI coding assistant (V1).

A small terminal tool like OpenCode. You chat with an AI, and the AI can
read, create and edit files in your project. It uses Groq, Cloudflare or
OpenRouter (free models) and switches provider automatically when one fails.

## 1. Install

You need Python 3.9 or newer.

```
cd exposure-code
python -m pip install -r requirements.txt
```

### 1B. Install the global command

Double-click `install.bat`, or run it from CMD:

```
cd exposure-code
install.bat
```

It runs:

```
python -m pip install -e .
where exposure
```

After that you do NOT need to `cd` into `exposure-code` anymore. From any folder:

```
cd C:\Users\YourName\Desktop
exposure
```

The HOME screen opens. The footer shows the folder where you typed the
command, for example `C:\Users\YourName\Desktop`.

`config.json` and `memory/` are still found in the exposure-code project
folder (where the code lives), not in the CMD folder. The `.env` file is
read from `~/.exposure/.env` first (see below).

If `where exposure` fails, add the Python Scripts folder to your PATH, then
open a new CMD. `install.bat` prints the exact folder.

## 2. Add your API key

1. Get a free key at <https://openrouter.ai/keys>
2. Copy `.env.example` to `.env` (or to `~/.exposure/.env`, outside Dropbox)
   and put your own keys in it:

```
OPENROUTER_API_KEY=your_key_here
```

The key lives only in `.env`. It is never written in the code. Do not share
this file and do not commit it. A `.env` in the project folder still works,
but that folder is synced to the cloud, so `~/.exposure/.env` is safer.
`EXPOSURE_ENV_FILE` can point to any other location.

## 3. Run

Global command from any folder:

```
exposure
```

Or run from the project folder:

```
python exposure.py
```

This starts the Textual UI with three screens: Home, Commands and Session Chat.
Press `ctrl+p` on any screen to open the command popup.
The popup also has Thinking mode, Fast mode, Agent mode, personality and the
EXPOSURE.md behavior toggles.
The footer shows the current mode.

Inside the session input, type `/` to open the slash menu above the input.
Type more to filter, use up/down, then Enter or Tab to complete. Esc closes it.

By default the workspace is the folder where you typed the command. The footer
shows that folder. To work in another folder, give the path:

```
exposure C:\my\project
python exposure.py ~/my-project
```

For the old plain terminal chat, run:

```
exposure --cli
```

Tip: use a black terminal background to get the black and yellow hacker look.

MCP is ready out of the box (a demo MCP server is enabled in `config.json`).
In a session, try:

```
/mcp
/mcp call demo.echo {"text": "hello"}
/mcp call demo.add {"a": 2, "b": 3}
```

Or just ask the AI to use the demo MCP tool. See [MCP servers](#mcp-servers)
below for adding your own servers.

## Commands

| Command | What it does |
| --- | --- |
| `/help` | show all commands |
| `/model` | show model list, pick a number, saved to config.json |
| `/read <file>` | show a file with line numbers |
| `/edit <file> <instruction>` | AI edits the file, you see a diff, then y/n |
| `/create <file>` | AI creates a file, you see a preview, then y/n |
| `/run <command>` | run a command (asks y/n first) |
| `/list` | list project files |
| `/clear` | clear the screen and the chat memory |
| `/undo` | restore the last file edit |
| `/new [name]` | start a new session |
| `/sessions` | list all sessions |
| `/switch <number>` | switch to a session |
| `/rename <name>` | rename the current session |
| `/delete <number>` | delete a session (asks y/n) |
| `/mcp` | list MCP servers and their tools |
| `/mcp connect` | connect / reconnect all MCP servers (same as reload) |
| `/mcp reload` | reconnect to the configured MCP servers |
| `/mcp call <server.tool> {json}` | call an MCP tool by hand (asks y/n) |
| `/exit` | quit |

Or just type a normal message and chat with the AI.
The AI can read your project files by itself before it answers coding questions.

In the Textual UI, `ctrl+p` opens this popup menu:
Switch model, New session, Switch session, Open settings, View status,
Switch theme, Thinking mode, Fast mode, Agent mode on/off, Help.
Type to filter, up/down to select, enter to open, esc to close.

## Behavior file (EXPOSURE.md)

The app creates `EXPOSURE.md` in the workspace folder on first start:

```
guardrail = true        # safe commands only, ask before running
confirm_write = true    # ask before file create / edit / delete
auto_fix = true         # agent mode fixes a failed test by itself
auto_switch = true      # pick the model for each message
personality = normal    # one of personalities/*.md

## Instructions
# Your own rules for the AI go here (added to the system prompt).
```

Edit the file, then `Ctrl+P` > Reload behavior. The same menu has
Guardrail: ON/OFF, Confirm write: ON/OFF, Auto fix: ON/OFF, Auto switch:
ON/OFF and Agent mode: ON/OFF; each label shows the current state and
clicking it writes EXPOSURE.md (or config.json) and shows a toast. The
sidebar always shows PERSONALITY, GUARDRAIL, AUTO SWITCH and MODEL LOCKED.

## Personalities

`personalities/` holds one Markdown file per mode: `teacher`, `lazy`,
`hacker`, `yandere`, `normal`, `student`, `roast`. Each file has a name,
tone, language, answer length, rules and an example reply.

`Ctrl+P` > Switch personality lists every `.md` file in that folder. Drop a
new file in (for example `testmode.md`), choose Reload behavior, and it
appears in the menu. Switching needs no restart: the next message uses the
new tone, and the choice is saved as `personality = <name>` in EXPOSURE.md.

## Session name

The first message names a new session automatically (short, max 24 chars).
A name you set yourself (`/rename` or double click the tab) always wins and is
saved with the session. Choosing a model updates BRAIN and MODEL in the
sidebar right away.

## Auto model

The app picks a model for each message:

- coding question: `z-ai/glm-5.3:free`
- image / vision: `google/gemma-4-31b-it:free`
- fast simple: `nvidia/nemotron-3.5-lightning:free`

The sidebar shows AUTO MODEL. A `/model` choice is MANUAL and wins until you
pick "Auto (pick for me)" again.

## Agent mode

Agent mode makes the AI plan, read files, edit files and run the test.
The chat shows a checklist: PLAN, READ, EDIT, TEST, DONE.
If the test fails, it reads the error, fixes the code and runs again.
It stops after 3 fix loops (LOOP 1/3, 2/3, 3/3) and tells you.

## MCP servers

EXPOSURE CODE has a built-in MCP client (stdio and Streamable HTTP, no extra
library). A small **demo server** ships with the app and is enabled in
`config.json`, so MCP works right after install without HexStrike, Node or
any other server:

```json
"mcp": {
  "max_prompt_tools": 60,
  "prompt_description_chars": 100,
  "servers": {
    "demo": {
      "command": "{python}",
      "args": ["{root}/mcp_servers/demo_server.py"],
      "enabled": true,
      "timeout": 30
    }
  }
}
```

The demo server gives four tools: `demo.echo`, `demo.add`,
`demo.current_time` and `demo.system_info`. Try it by hand (no API key
needed for `/mcp` and `/mcp call`):

```
/mcp
/mcp call demo.echo {"text": "hello"}
/mcp call demo.add {"a": 2, "b": 3}
```

Or ask the AI, for example "use the demo MCP tool to add 2 and 3". The AI
calls MCP tools by itself, the same way it uses READ or RUN: every connected
tool is shown to the AI in the system prompt, you only answer the y/N
confirmation. `Ctrl+P` > MCP servers connects them and lists every tool.

`{python}` is replaced with the Python running the app and `{root}` with the
app folder, so the demo server works from any workspace on Windows, Linux
and macOS. The same placeholders work in `command`, `args`, `cwd` and `env`
values of any stdio server.

### Add your own server

Add more entries to `mcp.servers` in `config.json`:

```json
"mcp": {
  "servers": {
    "filesystem": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "."],
      "enabled": true,
      "timeout": 30
    },
    "remote": {
      "url": "http://localhost:3001/mcp",
      "headers": {"Authorization": "Bearer token-here"},
      "enabled": true
    }
  }
}
```

- `command` + `args` starts a local server over stdio (default `cwd` is the
  workspace folder). `env` adds environment variables.
- `url` uses Streamable HTTP (JSON or SSE answers). `token_env` names an
  environment variable for a Bearer token, or put a full `headers` object.
- `enabled: false` keeps a server in the file without starting it.
- `timeout` is seconds per request (default 30).
- `mcp.max_prompt_tools` is how many tools are listed in the system prompt
  (default 60). Raise it for a big server like HexStrike (150 tools); every
  tool listed costs context, so 150 tools is about 30 KB of prompt text.
- `mcp.prompt_description_chars` cuts each tool description in the prompt
  (default 100). Lower it if a small model gets confused by a long tool list.
- `mcp.servers.<name>.timeout` is per request; HexStrike calls can take
  minutes, so set it to 300.

### HexStrike AI (optional)

If you have HexStrike AI installed (Linux/Kali/Parrot), start its backend
(`hexstrike_server`, default port 8888) and add this entry to
`mcp.servers`:

```json
"hexstrike": {
  "command": "/usr/bin/python3",
  "args": [
    "/usr/share/hexstrike-ai/hexstrike_mcp.py",
    "--server", "http://127.0.0.1:8888",
    "--timeout", "300"
  ],
  "timeout": 300,
  "enabled": true
}
```

HexStrike exposes 150 tools, so also set `"max_prompt_tools": 150` and
`"prompt_description_chars": 80` under `mcp` to keep the prompt smaller.
Adjust the paths to your install. HexStrike scans only systems you are
allowed to test.

### How the AI calls a tool

The action the AI writes looks like this:

```
[[MCP: server.tool]]
{"argument": "value"}
[[END]]
```

The body is one JSON object with the tool arguments (`{}` when none). The
result comes back in the next message, like READ. With the guardrail on,
every MCP call asks y/n first. Servers connect in the background at start,
so the first message does not wait for them. `/mcp` lists connected servers
and tools, `/mcp connect` (or `/mcp reload`) reconnects after editing
`config.json`, and `/mcp call demo.echo {"text": "hello"}` calls a tool by
hand when you want to skip the AI. Results are cut at 4000 characters in one
round, so big outputs stay small.

MCP servers run with your user permissions, outside the workspace sandbox.
Only add servers you trust.

## Backups

Before an edit, overwrite or delete, the old file is copied to `memory/backups/`.
`/undo` restores the newest backup for the current workspace.

## Safety

- File create, file edit, file delete and command run ask y/n first
  (controlled by EXPOSURE.md).
- With the guardrail on, destructive commands are blocked and every command
  asks first.
- Edits and creates show a diff (what changes) before saving.
- Every file tool (read, create, edit, delete) only touches files inside the
  current workspace folder.
- Files named `.env` are never read by the AI.

## Models and fallback

The provider order is Groq, Cloudflare, then OpenRouter. The model list is in
`config.json`. If a model fails (404, 429 rate limit, timeout, empty answer),
EXPOSURE CODE switches to the next model in the list automatically. A failed
model is skipped for a few minutes, so the same error is not shown again and
again. The footer shows the workspace folder and the model; when a model
fails, one line shows that the next model is being tried.

To change the list, edit the `models` part in `config.json`.

Streaming is on by default: the answer arrives piece by piece and the
thinking animation stops at the first token. Set `"stream": false` in
`config.json` to turn it off.

## Files

```
exposure.py          start here, has main()
pyproject.toml       global command: exposure = exposure:main
install.bat          pip install -e . and check the exposure command
config.json          model list and settings (in the project folder)
.env                 your API key (preferred: ~/.exposure/.env)
core/                chat loop, brain, memory, prompt, command router,
                     auto model picker (model_select.py), backups,
                     EXPOSURE.md behavior (behavior.py), personalities,
                     MCP client (mcp.py)
personalities/       one .md file per personality mode
mcp_servers/         built-in demo MCP server (stdlib only)
providers/           Groq, Cloudflare and OpenRouter with fallback
tools/               read, edit, create, delete, search, run, list
ui/                  Textual app, colors, banner, terminal helpers, menus
commands/            the /slash commands (including /undo and /mcp)
memory/              chat history, sessions, summaries, backups
logs/error.log       errors are saved here, rotated at 1 MB
```

## Development

```
python -m pip install -r requirements.txt
python -m pip install pytest ruff
python -m pytest        # runs every phase test in its own process
python tests\run_all.py # the same tests without pytest
python -m ruff check .
```

The tests are also run by GitHub Actions on every push
(`.github/workflows/tests.yml`).

## Problems

- "No API key": check the `.env` file (see step 2).
- "Missing library": run `python -m pip install -r requirements.txt`
- "'exposure' is not recognized": run `install.bat`, then open a new CMD.
- "All models failed": free models can be busy. Wait a minute and try again.
  Details are in `logs/error.log`.

## About

```
Exposure Code Alpha
Built by curiosity, powered by AI.
Created by Alief, 18, passionate in IT field
© 2026 Alief | GitHub: khai88078-byte
Alpha version. Expect bugs.
```
