"""Streaming helper: parse OpenRouter Server-Sent Events lines."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from providers.openrouter import parse_sse_line  # noqa: E402


def _line(content):
    data = {"choices": [{"delta": {"content": content}}]}
    return "data: " + json.dumps(data)


def main():
    assert parse_sse_line(_line("hello")) == "hello"
    assert parse_sse_line(_line("")) is None
    assert parse_sse_line("data: [DONE]") is None
    assert parse_sse_line(": keep-alive") is None
    assert parse_sse_line("") is None
    assert parse_sse_line("data: not json") is None
    assert parse_sse_line("data: " + json.dumps({"choices": []})) is None
    assert parse_sse_line(
        "data: " + json.dumps({"choices": [{"delta": {"role": "assistant"}}]})
    ) is None
    print("STREAM PASS")


if __name__ == "__main__":
    main()
