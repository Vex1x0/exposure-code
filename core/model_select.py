"""Auto model picker for EXPOSURE CODE.

This does not touch OpenRouter. It only chooses which model name the app
puts first in config["model"]; the provider keeps its existing fallback.
"""
import re

CODING_MODEL = "z-ai/glm-5.3:free"
VISION_MODEL = "google/gemma-4-31b-it:free"
FAST_MODEL = "nvidia/nemotron-3.5-lightning:free"

CODES = {
    "coding": CODING_MODEL,
    "vision": VISION_MODEL,
    "fast": FAST_MODEL,
}

LABELS = {
    "coding": "CODING",
    "vision": "IMAGE/VISION",
    "fast": "FAST SIMPLE",
    "manual": "MANUAL",
}

IMAGE_WORDS = (
    "image", "picture", "photo", "screenshot", "screen shot", "vision",
    "visual", "ocr", "diagram", "draw", "logo", "thumbnail", "preview image",
)
CODING_WORDS = (
    "code", "python", "javascript", "typescript", "function", "bug", "error",
    "fix", "edit", "create file", "read file", "test", "pytest", "class",
    "api", "script", "repo", "project", "refactor", "implement", "compile",
    "syntax", "import", "git", "database", "sql", "html", "css", "react",
    "node", "command", "terminal", "json", "yaml", "regex", "debug",
)
FAST_WORDS = (
    "hello", "hi", "hey", "thanks", "thank you", "quick", "simple", "short",
    "just tell", "what is", "define", "date", "time", "translate", "joke",
    "spell", "how many", "yes or no",
)
IMAGE_EXT = re.compile(r"\.(?:png|jpe?g|gif|bmp|webp|svg|tiff?)\b", re.I)
VISION_WORDS = ("vl", "vision", "omni", "gemma", "llava", "pixtral",
                "gpt-4o", "gemini", "claude")


def supports_vision(model):
    """True when the model name looks like an image/vision model."""
    name = str(model or "").lower()
    return any(word in name for word in VISION_WORDS)


def classify(text):
    """Return (kind, model, label) for one user message."""
    value = str(text or "").strip()
    low = value.lower()

    if any(word in low for word in IMAGE_WORDS) or IMAGE_EXT.search(value):
        kind = "vision"
    elif any(word in low for word in CODING_WORDS):
        kind = "coding"
    elif (len(value) <= 60 and any(word in low for word in FAST_WORDS)) or \
            len(low.split()) <= 3:
        kind = "fast"
    else:
        kind = "coding"

    return kind, CODES[kind], LABELS[kind]


def choose(text, mode="normal", manual_model=False, manual_name=None):
    """Pick the model to use. A manual /model choice always wins."""
    if manual_model and manual_name:
        return str(manual_name), "manual", LABELS["manual"]
    if mode == "fast":
        return FAST_MODEL, "fast", LABELS["fast"]
    kind, model, label = classify(text)
    return model, kind, label


__all__ = ["CODING_MODEL", "VISION_MODEL", "FAST_MODEL", "classify", "choose",
           "supports_vision"]
