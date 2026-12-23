# ERROR REFERENCE - EXPOSURE CODE

Every error is also saved in `logs/error.log` (rotated at 1 MB, keeps
`error.log.1` .. `error.log.3`). The latest provider problem is shown in the
chat and in the sidebar (`BRAIN`, `USAGE`).
`Ctrl+P` > View status shows the current session, model, provider and behavior.

## 1. HTTP status codes (from a provider)

| Code | Shown as | Meaning | What to do |
| --- | --- | --- | --- |
| 400 | HTTP 400 bad request | The request was malformed (often a model that cannot handle the message format). | Try another model (`/model`), or send a shorter message. |
| 401 | HTTP 401 key invalid | The API key is wrong or expired. | Check the key in `~/.exposure/.env`. Cloudflare needs `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_API_TOKEN`. |
| 402 | HTTP 402 payment required | Out of credits / paid plan needed. | Top up the provider account or use another provider. Shown as `SKIP 402`. |
| 403 | HTTP 403 forbidden | The key is valid but not allowed (region, model access). | Check the provider dashboard, or use another provider. |
| 404 | HTTP 404 not found | The model name does not exist anymore. | Edit the `models` list in `config.json`. |
| 413 | HTTP 413 | The message is too big for the model. | Send less: shorter text, fewer attached files. |
| 429 | HTTP 429 rate limit | Too many requests or tokens per minute. | Wait 30-60 s, or switch provider/model. Shown as `LIMIT - switch next brain`. |
| 500 / 502 / 503 / 504 | HTTP 5xx | The provider is broken or busy. | Automatic retry happens once; if it keeps failing, try later or another provider. |

## 2. Provider messages

| Message | Meaning | What to do |
| --- | --- | --- |
| `GROQ SKIP: missing GROQ_API_KEY` | No key for that provider. | Add it to `~/.exposure/.env` or ignore it (other providers continue). |
| `CLOUDFLARE SKIP: missing CLOUDFLARE_ACCOUNT_ID` / `..._API_TOKEN` | Same for Cloudflare. | Add both values. |
| `<PROVIDER> SKIP: HTTP 401 key invalid` | Bad key (warned once per run). | Fix the key. |
| `<PROVIDER> SKIP 402` | No credits. | Top up or switch. |
| `<PROVIDER>: LIMIT - switch next brain` | Rate limited (429). | Wait or switch model/provider. |
| `<PROVIDER>: timeout` | The request took longer than `timeout` (60 s). | Check internet, try again, or lower the context. |
| `Cannot reach OpenRouter / Groq / Cloudflare` | Network problem. | Check the internet connection. |
| `<PROVIDER>: empty answer` | The model returned nothing. | Try again or switch model. |
| `<PROVIDER>: bad JSON` | The response was not valid JSON. | Usually temporary - try again. |
| `All models failed. Last error: ...` | Every model of that provider failed. | See the last error, details in `logs/error.log`. |
| `All providers failed. Last error: ...` | Every provider failed. | Wait a minute and retry, check keys. |
| `No API key. Add OPENROUTER_API_KEY=... to the .env file.` | Nothing loaded from `.env`. | Check `C:\Users\Rosnina80\.exposure\.env`. |

`FALLBACK: GROQ` in the sidebar is not an error: it means the locked provider
failed temporarily (429/5xx/timeout) and another one answered this time. The
next message tries the locked provider again.

## 3. App messages

| Message | Meaning | What to do |
| --- | --- | --- |
| `LIMIT - switch brain` | The AI hit a rate limit. | Wait or switch model/provider. |
| `Missing library: ...` | A Python package is not installed. | `python -m pip install -r requirements.txt` |
| `Folder not found: ...` | The folder given on the command line does not exist. | Check the path or create the folder. |
| `Unexpected error: ...` | A bug or a file problem, saved to the log. | Read `logs/error.log`. |
| `Fatal error: ...` | Startup problem, saved to the log. | Read `logs/error.log`. |
| `Stopped: too many steps for one question` | The AI used more than `max_rounds` steps. | Raise `max_rounds` in `config.json` or split the task. |
| `The AI sent a CREATE/EDIT without [[END]]` | Broken action format from the model. | Ask again; a stronger model helps. |

## 4. Tool (file) errors

| Message | Meaning |
| --- | --- |
| `Path is outside the project folder` | The workspace sandbox blocked it (`/open` changes the workspace). |
| `File not found: ... (use CREATE for a new file)` | EDIT/READ on a missing file. |
| `This is a folder, not a file` | CREATE with a folder path. |
| `Only files can be deleted, not folders` | DELETE with a folder path. |
| `File is too big (over 1 MB)` | Read limit. |
| `This looks like a binary file, not text` / `File is not UTF-8 text` | Not a text file. |
| `Secret files (.env) are not read` / `.env is protected` | By design: the AI can never touch `.env`. |
| `The new content is empty. Edit cancelled.` | Empty EDIT body. |
| `Empty command` | RUN with nothing. |
| `Guardrail blocked this command (...)` | A destructive command while the guardrail is ON. Turn it off in `Ctrl+P` only if you really mean it. |
| `Folder not found: ...` | LIST on a missing folder. |
| `Nothing to search for` | SEARCH with empty text. |
| `Empty folder path` / `Not a folder: ...` | `/open` with a bad path. |

## 5. Python errors you may see

| Error | Meaning | Fix |
| --- | --- | --- |
| `ModuleNotFoundError: No module named 'x'` | A package is missing. | `python -m pip install x` (or `-r requirements.txt`). |
| `UnicodeEncodeError: 'charmap' codec ...` | The Windows console cannot print a Unicode character. | Run with `set PYTHONIOENCODING=utf-8` (PowerShell: `$env:PYTHONIOENCODING='utf-8'`). |
| `PermissionError` | A file is locked or not writable. | Close the app using it, or run as a user with access. |
| `requests.exceptions.ConnectionError` | No network. | Check the internet / proxy. |
| `requests.exceptions.Timeout` | Provider too slow. | Retry, or raise `timeout` in `config.json`. |

## 6. Config problems

A broken `config.json` never crashes the app: each bad value is logged
(`load_config ... bad value ... using default`) and the default is used.
Fix the value in `config.json` (types: text, number, list of model names).

Behavior switches (Guardrail, Confirm write, Auto fix, Auto switch,
personality) live in `EXPOSURE.md` - see `Ctrl+P` for their current state.

## 7. Where to look

1. The chat line that just appeared (short reason).
2. Sidebar: `BRAIN`, `MODEL LOCKED`, `USAGE` (bars per provider).
3. `Ctrl+P` > View status.
4. `logs/error.log` (full traceback and provider response).
