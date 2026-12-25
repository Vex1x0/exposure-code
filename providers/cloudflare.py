"""Cloudflare Workers AI brain."""
import requests

from core import log_error
from providers.common import (
    ProviderError,
    ProviderSkip,
    env,
    extract_cloudflare_text,
    extract_usage,
    http_post,
    http_reason,
    log_failure,
    models_for,
)
from ui import terminal

NAME = "CLOUDFLARE"
URL = ("https://api.cloudflare.com/client/v4/accounts/{account}"
       "/ai/run/{model}")
MODELS = [
    "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
    "@cf/openai/gpt-oss-120b",
    "@cf/qwen/qwen3-30b-a3b-fp8",
]


def ask(messages, config, on_delta=None):
    """Try Cloudflare models. Returns (text, model)."""
    account = env("CLOUDFLARE_ACCOUNT_ID", "CF_ACCOUNT_ID",
                  "CLOUDFLARE_ACCOUNT", "CF_ACCOUNT")
    token = env("CLOUDFLARE_API_TOKEN", "CF_API_TOKEN", "CLOUDFLARE_TOKEN",
                "CF_TOKEN", "CLOUDFLARE_API_KEY", "CF_API_KEY")
    if not account:
        raise ProviderSkip(NAME, "missing CLOUDFLARE_ACCOUNT_ID")
    if not token:
        raise ProviderSkip(NAME, "missing CLOUDFLARE_API_TOKEN")

    timeout = config.get("timeout", 60)
    headers = {"Authorization": "Bearer " + token,
               "Content-Type": "application/json"}
    last = "no model"
    for model in models_for(NAME, MODELS, config):
        url = URL.format(account=account, model=model)
        try:
            resp = http_post(url, headers, {"messages": messages}, timeout)
        except requests.exceptions.Timeout:
            last = "timeout"
            terminal.warn(f"{NAME} {model} skip: timeout")
            continue
        except requests.exceptions.ConnectionError as error:
            log_error("cloudflare connection", error)
            raise ProviderError("cannot reach Cloudflare")
        except requests.exceptions.RequestException as error:
            log_error("cloudflare request", error)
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
        if isinstance(data, dict) and data.get("success") is False:
            errors = data.get("errors") or []
            detail = errors[0].get("message") if errors and isinstance(
                errors[0], dict) else "API error"
            log_error(f"{NAME} {model}", str(errors)[:800])
            terminal.warn(f"{NAME} {model} skip: {str(detail)[:60]}")
            last = "API error"
            continue

        text = extract_cloudflare_text(data)
        if not text:
            last = "empty answer"
            terminal.warn(f"{NAME} {model} skip: empty answer")
            continue
        usage = extract_usage(data)
        terminal.set_model(model)
        return text, model, usage

    raise ProviderError(last)
