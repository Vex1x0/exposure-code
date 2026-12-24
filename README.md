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
cd C:\Users\Rosnina80\Desktop
exposure
```

The HOME screen opens. The footer shows the folder where you typed the
command, for example `C:\Users\Rosnina80\Desktop`.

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

## Commands

| Command | What it does |
| --- | --- |
| `/help` | show all commands |
| `/model` | show model list, pick a number, saved to config.json |
| `/mcp [status|reload|stop|enable|disable|tools]` | MCP discovery and status (no AI tool calls) |
| `/account [status|enable|disable|feature]` | account/paid features (all OFF by default) |
| `/read <file>` | show a file with line numbers |
| `/edit <file> <instruction>` | AI edits the file, you see a diff, then y/n |
| `/create <file>` | AI creates a file, you see a preview, then y/n |
| `/run <command>` | run a command (asks y/n first) |
| `/list` | list project files |
| `/clear` | clear the screen and the chat memory |
| `/undo` | restore the last file edit |
| `/rollback [n]` | restore the last n file edits |
| `/index [build|search]` | codebase index: build, search or stats |
| `/secrets` | scan project files for keys (no values shown) |
| `/git [status|diff|log|add|commit|branch|checkout]` | git in the workspace |
| `/test [args]` | run project tests (AI fixes a failure if auto fix is on) |
| `/permission [ask|read|full]` | permission mode for writes and commands |
| `/sandbox` | show command sandbox limits |
| `/remember <fact>` | save a project fact for every chat |
| `/memory [clear]` | show or clear project memory |
| `/route <text>` | show which model the router picks |
| `/tokens` | show context and token usage |
| `/image <path>` | send a local image to the vision model |
| `/screenshot [code]` | capture the screen (code = UI to code) |
| `/lint [path]` | check syntax and simple style issues |
| `/structure [path]` | list imports, functions and classes |
| `/format <file>` | clean whitespace (diff + y/n + backup) |
| `/diff [path]` | show git diff |
| `/config [get|set|reset]` | view or change config.json settings |
| `/export [n] [md|json] [path]` | export a session transcript (redacted) |
| `/import <file>` | import a .md or .json transcript |
| `/new [name]` | start a new session |
| `/sessions` | list all sessions |
| `/switch <number>` | switch to a session |
| `/rename <name>` | rename the current session |
| `/delete <number>` | delete a session (asks y/n) |
| `/exit` | quit |

Or just type a normal message and chat with the AI.
The AI can read your project files by itself before it answers coding questions.

In the Textual UI, `ctrl+p` opens the Command Center. Every entry is a
clickable button: click a command to read what it does and how to use it
(what it does, steps, examples and the slash command), then click the
action button to run it. Press Enter to run the selected command, Esc to
close. Typing in the box filters the list.

The UI uses the Tokyo Night color theme by default (16 themes in total),
with light CSS animations on hover, selection, theme switch and a working
spinner while the AI thinks. The Home screen has quick buttons (Commands,
MCP, Models, Themes, Help) and the first-run text is written for people
without an IT background. Clickable buttons also appear in confirmations,
text prompts, info screens, list menus and the slash (/) command menu.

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
sidebar always shows PERSONALITY, SAFE MODE (guardrail), AUTO SWITCH and
MODEL LOCKED.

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

## Advanced tools (P1–P6)

- **Permissions and sandbox**: `/permission ask|read|full` controls file writes
  and commands. Every spawned command runs with API keys removed from its
  environment, a timeout and capped output (`/sandbox`).
- **Codebase index and secret scan**: `/index build`, `/index search <word>`
  and `/secrets`. The scanner reports only file, line and kind, never values.
- **Git, tests and code quality**: `/git`, `/test`, `/lint`, `/structure`,
  `/format`, `/diff`. The AI can also use `[[INDEX]]`, `[[STRUCTURE]]`,
  `[[LINT]]`, `[[DIFF]]` and `[[TEST]]` actions. Multiple file edits get one
  combined diff approval; `/rollback [n]` restores several edits at once.
- **Project memory and token saver**: `/remember <fact>` stores notes added to
  every chat. Old middle messages are trimmed when a conversation grows.
- **Images and screenshots**: paste or drag an image, `/image <path>` or
  `/screenshot [code]`. For a non-vision model the app switches to the vision
  model for that one message and switches back afterwards.
- **Sessions and config**: `/export` and `/import` move Markdown or JSON
  transcripts (keys are redacted). `/config get|set|reset` edits safe settings.
- **MCP and account**: MCP stays phase 1 (stdio discovery/status only, no AI
  tool calls). All account and paid features are OFF by default and make no
  network calls.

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
                     permissions, secrets, index, project_memory,
                     token_saver, session_export, mcp, account
personalities/       one .md file per personality mode
providers/           Groq, Cloudflare and OpenRouter with fallback
tools/               read, edit, create, delete, search, run, list,
                     sandbox, git_tool, test_runner, code_quality, screenshot
ui/                  Textual app, colors, banner, terminal helpers, menus
commands/            the /slash commands (including /undo)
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
