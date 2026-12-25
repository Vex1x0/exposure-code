"""OpenRouter brain: sends the chat to OpenRouter, switches model if one fails."""
import json
import os
import re
import time

import requests

from core import log_error
from providers.common import extract_usage, http_post
from ui import terminal

URL = "https://openrouter.ai/api/v1/chat/completions"
COOLDOWN = 180  # seconds to skip a model after it failed
FAILED = {}  # model -> (time of failure, reason)


def cooling(model):
    """Return the reason a model is skipped, or None if it can be tried."""
    item = FAILED.get(model)
    if not item:
        return None
    when, reason = item
    if time.time() - when > COOLDOWN:
        del FAILED[model]
        return None
    return reason


def reset_failures():
    """Forget failed models (used when the user picks a model)."""
    FAILED.clear()


class AIError(Exception):
    """The AI could not answer."""


def merge_system(messages):
    """Put the system text into the first user message (some models need this)."""
    if messages[0]["role"] != "system":
        return messages
    rest = [dict(m) for m in messages[1:]]
    system_text = messages[0]["content"]
    if rest and rest[0]["role"] == "user":
        content = rest[0].get("content")
        if isinstance(content, list):  # text + image parts
            content = [dict(part) for part in content]
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    part["text"] = system_text + "\n\n" + str(part.get("text", ""))
                    break
            else:
                content.insert(0, {"type": "text", "text": system_text})
            rest[0]["content"] = content
        else:
            rest[0]["content"] = system_text + "\n\n" + str(content or "")
    else:
        rest.insert(0, {"role": "user", "content": system_text})
    return rest


def error_text(resp):
    """Get a short error message from a failed response."""
    try:
        err = resp.json().get("error")
        if isinstance(err, dict):
            return str(err.get("message", err))
        if err:
            return str(err)
    except (ValueError, AttributeError):
        pass
    return resp.text[:150]


def post(model, messages, key, timeout, stream=False):
    """Send one request to OpenRouter."""
    headers = {
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
        "X-Title": "EXPOSURE CODE",
    }
    body = {"model": model, "messages": messages}
    if stream:
        body["stream"] = True
    return http_post(URL, headers, body, timeout, stream=stream)


def parse_sse_line(line):
    """One line of a streamed answer -> text piece, or None.

    OpenRouter sends Server-Sent Events: "data: {...json...}" lines and a
    final "data: [DONE]". Keep-alive comments and empty pieces give None.
    """
    line = str(line or "").strip()
    if not line.startswith("data:"):
        return None
    data = line[len("data:"):].strip()
    if not data or data == "[DONE]":
        return None
    try:
        payload = json.loads(data)
    except ValueError:
        return None
    choices = payload.get("choices") if isinstance(payload, dict) else None
    if not choices:
        return None
    delta = choices[0].get("delta") or {}
    return delta.get("content") or None


def stream_text(resp, on_delta, stop=None):
    """Read an SSE stream and send every text piece to on_delta.

    stop() is called once, at the first token (it ends the spinner).
    """
    parts = []
    for raw in resp.iter_lines():
        line = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
        piece = parse_sse_line(line)
        if piece:
            if stop is not None and not parts:
                stop()
            parts.append(piece)
            on_delta(piece)
    return "".join(parts).strip()


def try_model(model, messages, key, timeout, on_delta=None, stop=None):
    """Try one model. Returns (text, model, usage) or (None, reason, None)."""
    try:
        resp = post(model, messages, key, timeout, stream=on_delta is not None)
        if resp.status_code == 400 and messages[0]["role"] == "system":
            resp = post(model, merge_system(messages), key, timeout,
                        stream=on_delta is not None)
    except requests.exceptions.Timeout:
        return None, "timeout", None
    except requests.exceptions.ConnectionError as error:
        log_error("openrouter connection", error)
        raise AIError("Cannot reach OpenRouter. Check your internet connection.")
    except requests.exceptions.RequestException as error:
        log_error("openrouter request", error)
        return None, "request error", None

    if resp.status_code == 401:
        raise AIError("OpenRouter says the API key is not valid (401). "
                      "Check the .env file.")
    if resp.status_code != 200:
        return None, f"HTTP {resp.status_code}: {error_text(resp)[:80]}", None

    if on_delta is not None:
        text = stream_text(resp, on_delta, stop)
        if not text:
            return None, "empty answer", None, None
        # Streamed replies do not carry usage in the chunks; estimate later.
        return text, model, {}

    try:
        data = resp.json()
    except ValueError:
        return None, "bad JSON", None
    if not isinstance(data, dict):
        return None, "bad JSON", None
    if data.get("error"):
        return None, str(data["error"])[:100], None
    try:
        text = data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        return None, "empty answer", None
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    if not text:
        return None, "empty answer", None
    usage = extract_usage(data)
    return text, model, usage


def ask(messages, config, on_delta=None):
    """Ask the AI. Returns (text, model_used). Raises AIError if all models fail.

    on_delta(text) receives the answer piece by piece when it is given.
    """
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        raise AIError("No API key. Add OPENROUTER_API_KEY=your_key to the .env file.")

    models = [m for m in config.get("models", [])
              if m and "toolcall" not in m]
    first = config.get("model")
    if first and "toolcall" not in first and (
            first in models
            or str(config.get("provider", "")).upper() == "OPENROUTER"):
        models = [first] + [m for m in models if m != first]
    timeout = config.get("timeout", 60)
    last_error = "no model to try"
    switched = False

    for index, model in enumerate(models):
        reason = cooling(model)
        if reason:
            last_error = f"{model}: {reason}"
            continue
        with terminal.thinking("thinking...") as stop:
            text, _tried_model, payload = try_model(model, messages, key,
                                                    timeout, on_delta,
                                                    stop if on_delta else None)
        if text:
            terminal.set_model(model)
            if switched:
                terminal.info(f"model: {model}")
            return text, model, payload
        reason = payload
        FAILED[model] = (time.time(), reason)
        last_error = f"{model}: {reason}"
        log_error("model failed", last_error)
        more = any(cooling(m) is None for m in models[index + 1:])
        if more:
            switched = True

    raise AIError("All models failed. Last error: " + last_error
                  + " (details in logs/error.log)")
