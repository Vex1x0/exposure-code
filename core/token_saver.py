"""Keep the prompt inside the context budget.

Rough estimate: about 4 characters per token. The system prompt and the
newest messages are always kept; older middle messages are dropped first.
"""
CHARS_PER_TOKEN = 4


def estimate(text):
    """Rough token count of text (or of a message content list)."""
    if isinstance(text, list):
        total = 0
        for part in text:
            if isinstance(part, dict):
                total += len(str(part.get("text", "")))
                if part.get("type") == "image_url":
                    total += 1000  # an image is not free
            else:
                total += len(str(part))
        return max(1, total // CHARS_PER_TOKEN)
    return max(1, len(str(text)) // CHARS_PER_TOKEN)


def message_tokens(message):
    return estimate(message.get("content", "")) + 4


def total_tokens(messages):
    return sum(message_tokens(message) for message in messages)


def fit(messages, max_tokens=128000, keep_last=4):
    """Drop old middle messages until the prompt fits. Returns a new list."""
    messages = list(messages)
    if not messages or total_tokens(messages) <= max_tokens:
        return messages
    system = messages[0] if messages[0].get("role") == "system" else None
    rest = messages[1:] if system else messages
    tail = rest[-keep_last:] if keep_last else []
    middle = rest[:len(rest) - len(tail)]
    kept = list(middle)
    while kept and total_tokens(([system] if system else []) + kept + tail) \
            > max_tokens:
        kept.pop(0)
    result = ([system] if system else []) + kept + tail
    if system is not None and not kept:
        note = {"role": "system",
                "content": "[older chat messages were trimmed to save tokens]"}
        result.insert(1, note)
    return result


__all__ = ["estimate", "fit", "message_tokens", "total_tokens"]
