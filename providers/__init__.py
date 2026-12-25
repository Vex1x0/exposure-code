"""AI providers and the fallback order.

Order: Groq, Cloudflare, OpenRouter.
A manual /model choice is tried first, then the normal order.
"""
import time

from core import log_error, memory
from providers import cloudflare, common, groq, openrouter
from providers.common import ProviderError, ProviderSkip
from ui import terminal

ORDER = [
    ("GROQ", groq),
    ("CLOUDFLARE", cloudflare),
    ("OPENROUTER", openrouter),
]

_WARNED = set()

# A locked provider only falls back on a temporary failure, never on a bad
# key, a missing model or a payment problem.
TRANSIENT = ("429", "500", "502", "503", "504", "timeout", "cannot reach",
             "connection")


def _transient(reason):
    low = str(reason).lower()
    return any(word in low for word in TRANSIENT)


def _locked(config):
    """True when the user picked one provider and it must stay first."""
    provider = str(config.get("provider", "")).upper()
    return bool(config.get("manual_lock")) and provider not in ("", "AUTO")


def last_provider():
    return common.LAST_PROVIDER


def set_last_provider(name):
    """Show a manual choice in the sidebar before the next reply."""
    common.LAST_PROVIDER = str(name or "")


def _order(config):
    order = list(ORDER)
    manual = str(config.get("provider", "")).upper()
    if manual and manual != "AUTO":
        first = [item for item in order if item[0] == manual]
        rest = [item for item in order if item[0] != manual]
        order = first + rest
    return order


def openrouter_models(config):
    models = []
    for name in config.get("models", []):
        if name and "toolcall" not in name and name not in models:
            models.append(name)
    preferred = config.get("model")
    if preferred and preferred in models:
        models = [preferred] + [m for m in models if m != preferred]
    return models


def catalog(config):
    """All manual models: [(PROVIDER, [model, ...]), ...]."""
    return [
        ("GROQ", list(groq.MODELS)),
        ("CLOUDFLARE", list(cloudflare.MODELS)),
        ("OPENROUTER", openrouter_models(config)),
    ]


def _short_failure(name, reason):
    reason = str(reason)
    if "402" in reason:
        return f"{name} SKIP 402"
    low = reason.lower()
    if "429" in reason or "rate limit" in low or "limit" in low:
        return f"{name}: LIMIT - switch next brain"
    return f"{name}: {reason[:40]}"


def _show_skip(name, reason):
    reason = str(reason)
    if "402" in reason:
        terminal.warn(f"{name} SKIP 402")
        return
    if reason.startswith("missing") or "401" in reason or "403" in reason:
        if name in _WARNED:
            return
        _WARNED.add(name)
        terminal.warn(f"{name} SKIP: {reason}")
        return
    terminal.warn(_short_failure(name, reason))


def _count_usage(name, config, usage=None, elapsed=None, model=None,
                 estimated=None, status=None):
    """One provider attempt: 1 request, or estimated Cloudflare neurons.

    When the provider returns usage it is stored (input/output/reasoning/
    cache read/write). Otherwise tokens are estimated locally and flagged.
    """
    amount = 1
    if name == "CLOUDFLARE":
        try:
            amount = max(1, int(config.get("cloudflare_neurons_per_request", 100)))
        except (TypeError, ValueError):
            amount = 100
    tokens = dict(usage or {})
    try:
        memory.note_usage(name, amount, status=status, model=model,
                          elapsed=elapsed, estimated=estimated, **tokens)
    except Exception as error:
        log_error("usage count", error)


def ask(messages, config, on_delta=None):
    """Ask providers in order. Returns (text, model).

    With a manual lock the chosen provider is always first. A temporary
    failure (429/5xx/timeout) may use another provider for this one answer,
    shown as FALLBACK in the sidebar; the next message tries the lock again.
    on_delta(text) receives streamed pieces from providers that support it.
    """
    errors = []
    locked = _locked(config)
    for index, (name, module) in enumerate(_order(config)):
        fallback = locked and index > 0
        if locked and index == 0:
            log_error(
                f"MODEL_LOCK provider={name.lower()} "
                f"model={config.get('model', '?')} "
                f"auto_switch={str(bool(config.get('auto_switch', False))).lower()}")
        common.LAST_PROVIDER = ("FALLBACK: " + name) if fallback else name
        start = time.monotonic()
        try:
            text, model, usage = module.ask(messages, config, on_delta)
        except ProviderSkip as error:
            reason = str(error.reason)
            if not reason.startswith("missing"):
                _count_usage(name, config,
                             402 if "402" in reason else None)
            _show_skip(name, reason)
            errors.append(f"{name}: {reason}")
            if locked and not _transient(reason):
                raise openrouter.AIError(f"{name}: {reason}") from error
            continue
        except ProviderError as error:
            _count_usage(name, config)
            terminal.warn(_short_failure(name, error.reason))
            errors.append(f"{name}: {error.reason}")
            if locked and not _transient(error.reason):
                raise openrouter.AIError(f"{name}: {error.reason}") from error
            continue
        except openrouter.AIError as error:
            _count_usage(name, config)
            text = str(error)
            short = text.split("Last error:")[-1].strip()
            terminal.warn(_short_failure(name, short))
            errors.append(f"{name}: {short[:80]}")
            if locked and not _transient(text):
                raise
            continue
        except Exception as error:  # never crash the chat
            _count_usage(name, config)
            log_error(f"provider {name}", error)
            terminal.warn(f"{name} skipped: provider error")
            errors.append(f"{name}: provider error")
            if locked:
                raise openrouter.AIError(f"{name}: provider error") from error
            continue
        elapsed = time.monotonic() - start
        if not usage:
            # No usage from the provider: estimate locally and mark with ~.
            input_chars = sum(
                len(str(m.get("content", ""))) for m in (messages or []))
            usage = {
                "input": max(0, input_chars // 4),
                "output": max(0, len(text or "") // 4),
            }
            estimated = True
        else:
            estimated = False
        _count_usage(name, config, usage=usage, elapsed=elapsed,
                     model=model, estimated=estimated)
        common.LAST_PROVIDER = ("FALLBACK: " + name) if fallback else name
        common.LAST_MODEL = model
        memory.note_step(name)
        return text, model

    last = errors[-1] if errors else "no provider available"
    raise openrouter.AIError("All providers failed. Last error: " + last
                             + " (details in logs/error.log)")
