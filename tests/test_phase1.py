"""Phase 1: Mistral is gone from providers, catalog and config."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import load_config  # noqa: E402
from providers import catalog  # noqa: E402


def main():
    names = [name for name, _ in catalog(load_config())]
    assert names == ["GROQ", "CLOUDFLARE", "OPENROUTER"], names
    assert not os.path.exists(os.path.join(ROOT, "providers", "mistral.py"))
    config_text = json.dumps(load_config())
    assert "MISTRAL" not in config_text, config_text

    for folder, _dirs, files in os.walk(ROOT):
        if "__pycache__" in folder or "tests" in folder:
            continue
        for name in files:
            if not name.endswith(".py"):
                continue
            path = os.path.join(folder, name)
            with open(path, encoding="utf-8") as f:
                text = f.read().lower()
            assert "mistral" not in text, path

    print("PHASE 1 PASS")


if __name__ == "__main__":
    main()
