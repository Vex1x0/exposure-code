"""Groq brain: OpenAI-style chat endpoint."""
import requests

from core import log_error
from providers.common import (
    ProviderError,
    ProviderSkip,
    env,
    extract_openai_text,
    extract_usage,
    http_post,
    http_reason,
    log_failure,
    models_for,
)
from ui import terminal

NAME = "GROQ"
URL = "https://api.groq.com/openai/v1/chat/completions"
MODELS = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
]


def ask(messages, config, on_delta=None):
    """Try Groq models. Returns (text, model). Raises ProviderSkip/Error."""
    key = env("GROQ_API_KEY", "GROQ_KEY")
    if not key:
        raise ProviderSkip(NAME, "missing GROQ_API_KEY")

    timeout = config.get("timeout", 60)
    headers = {"Authorization": "Bearer " + key,
               "Content-Type": "application/json"}
    last = "no model"
    for model in models_for(NAME, MODELS, config):
        body = {"model": model, "messages": messages}
        try:
            resp = http_post(URL, headers, body, timeout)
        except requests.exceptions.Timeout:
            last = "timeout"
            terminal.warn(f"{NAME} {model} skip: timeout")
            continue
        except requests.exceptions.ConnectionError as error:
            log_error("groq connection", error)
            raise ProviderError("cannot reach Groq")
        except requests.exceptions.RequestException as error:
            log_error("groq request", error)
            last = "request error"
            terminal.warn(f"{NAME} {model} skip: request error")
            continue

        if resp.status_code in (401, 403):
            raise ProviderSkip(NAME, http_reason(resp))
        if resp.status_code != 200:
            reason = http_reason(resp)
            log_failure(NAME, model, resp)
            last = reason
            continue

        try:
            data = resp.json()
        except ValueError:
            last = "bad JSON"
            terminal.warn(f"{NAME} {model} skip: bad JSON")
            continue
        if isinstance(data, dict) and data.get("error"):
            last = str(data["error"])[:80]
            log_error(f"{NAME} {model}", last)
            terminal.warn(f"{NAME} {model} skip: API error")
            continue

        text = extract_openai_text(data)
        if not text:
            last = "empty answer"
            terminal.warn(f"{NAME} {model} skip: empty answer")
            continue
        usage = extract_usage(data)
        terminal.set_model(model)
        return text, model, usage

    raise ProviderError(last)
