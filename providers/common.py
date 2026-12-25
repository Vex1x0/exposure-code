"""Shared helpers for all AI providers.

Keys and tokens are only read from the environment. They are never printed.
"""
import os
import time

import requests

from core import log_error

_SESSION = requests.Session()  # one connection pool for every provider
RETRIES = 1                   # extra tries after the first one
BACKOFF = 1.0                 # seconds, doubled after each retry
# 429 is a quota ("try again in 30s"): retrying at once only makes it slower.
RETRY_CODES = {500, 502, 503, 504}


def http_post(url: str, headers: dict, body: dict, timeout: int,
              stream: bool = False) -> requests.Response:
    """POST with the shared Session and a short retry/backoff for busy servers.

    Raises the original requests error when the network is down. A normal
    HTTP response (even 4xx/5xx) is returned after the last try.
    """
    last = None
    for attempt in range(RETRIES + 1):
        try:
            resp = _SESSION.post(url, headers=headers, json=body,
                                 timeout=timeout, stream=stream)
        except requests.exceptions.RequestException as error:
            last = error
            if attempt >= RETRIES:
                raise
        else:
            if resp.status_code not in RETRY_CODES or attempt >= RETRIES:
                return resp
            last = resp
        time.sleep(BACKOFF * (2 ** attempt))
    if isinstance(last, requests.exceptions.RequestException):
        raise last
    return last


class ProviderSkip(Exception):
    """This provider cannot run (missing key, bad key, subscription)."""

    def __init__(self, provider, reason):
        super().__init__(f"{provider}: {reason}")
        self.provider = provider
        self.reason = reason


class ProviderError(Exception):
    """Every model of this provider failed."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


LAST_PROVIDER = ""
LAST_MODEL = ""


def env(*names):
    """First non-empty environment value. Never print the value."""
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def http_reason(resp):
    """Short reason for the user, for one failed HTTP response."""
    code = getattr(resp, "status_code", 0)
    label = {
        400: "bad request",
        401: "key invalid",
        402: "payment required",
        403: "forbidden",
        404: "not found",
        429: "rate limit",
    }.get(code, "error" if code >= 500 else "")
    text = f"HTTP {code}"
    return f"{text} {label}".strip()


def log_failure(provider, model, resp):
    """Full response goes to logs/error.log, not the chat."""
    try:
        body = resp.text
    except Exception:
        body = ""
    log_error(f"{provider} {model}", f"HTTP {resp.status_code}: {body[:800]}")


def extract_openai_text(data):
    """Text from an OpenAI-style chat response."""
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return ""
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
            elif isinstance(item, str):
                parts.append(item)
        content = "\n".join(parts)
    return str(content or "").strip()


def extract_cloudflare_text(data):
    """Cloudflare returns result.response or an OpenAI-style result."""
    result = data.get("result", data) if isinstance(data, dict) else data
    if isinstance(result, str):
        return result.strip()
    if isinstance(result, dict):
        response = result.get("response")
        if isinstance(response, str) and response.strip():
            return response.strip()
        if isinstance(response, dict):
            text = extract_openai_text(response)
            if text:
                return text
        text = extract_openai_text(result)
        if text:
            return text
    return ""


def models_for(provider, models, config):
    """Put a manual /model choice first when it belongs to this provider."""
    models = list(models)
    preferred = config.get("model")
    chosen_provider = str(config.get("provider", "")).upper()
    if chosen_provider == provider and preferred in models:
        return [preferred] + [m for m in models if m != preferred]
    return models


def extract_usage(data):
    """Normalize token usage from a provider JSON response.

    Returns a dict with any of: input, output, reasoning, cache_read,
    cache_write. Missing values are simply absent.
    """
    usage = {}

    def take(obj, *names):
        if not isinstance(obj, dict):
            return None
        for name in names:
            if name in obj and obj[name] is not None:
                return obj[name]
        return None

    u = data.get("usage") if isinstance(data, dict) else None
    if not isinstance(u, dict):
        u = {}
    taken = {}
    taken["input"] = take(u, "prompt_tokens", "input_tokens")
    taken["output"] = take(u, "completion_tokens", "output_tokens")
    taken["reasoning"] = take(u, "reasoning_tokens")
    taken["cache_read"] = take(u, "cache_read_tokens", "cached_tokens")
    taken["cache_write"] = take(u, "cache_write_tokens")
    for key, value in taken.items():
        if value is not None:
            try:
                usage[key] = int(value)
            except (TypeError, ValueError):
                pass

    # Cloudflare nests usage under result.usage; OpenRouter sometimes under
    # data.usage with different keys already handled above.
    if not usage and isinstance(data, dict) and isinstance(data.get("result"), dict):
        ru = data["result"].get("usage")
        if isinstance(ru, dict):
            for key in ("input_tokens", "output_tokens"):
                value = ru.get(key)
                if value is not None:
                    try:
                        usage["input" if key == "input_tokens" else "output"] = int(value)
                    except (TypeError, ValueError):
                        pass
    return usage


def provider_for_model(model):
    """Map a model name to its provider. Cloudflare models start with @cf/."""
    m = str(model or "")
    if m.startswith("@cf/"):
        return "CLOUDFLARE"
    return None
