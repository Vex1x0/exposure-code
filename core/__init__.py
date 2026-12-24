"""Core helpers: paths, config, .env loading and the error log."""
import json
import os
import traceback
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
# The project .env is still supported, but the safe place (outside Dropbox)
# is ~/.exposure/.env. EXPOSURE_ENV_FILE can point anywhere.
ENV_FILE = os.path.join(BASE_DIR, ".env")
HOME_ENV_FILE = os.path.join(os.path.expanduser("~"), ".exposure", ".env")
LOG_FILE = os.path.join(BASE_DIR, "logs", "error.log")
LOG_MAX_BYTES = 1_000_000  # error.log is rotated after 1 MB
LOG_KEEP = 3              # error.log.1 .. error.log.3 are kept

# Used when config.json is missing or broken
DEFAULT_CONFIG = {
    "brain": "openrouter",
    "provider": "AUTO",
    "model": "z-ai/glm-5.3:free",
    "models": [
        "z-ai/glm-5.3:free",
        "nvidia/nemotron-3-ultra-550b-a55b:free",
        "google/gemma-4-26b-a4b-it:free",
        "google/gemma-4-31b-it:free",
        "nvidia/nemotron-3.5-super-vl:free",
        "nvidia/nemotron-3.5-lightning:free",
        "prime-intellect/intellect-4:free",
        "~z-ai/glm-latest:free",
        "~recursive/flint-latest:free",
        "recursive/flint-v1.1:free",
        "liquid/lfm-3-1.7b:free",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
        "openrouter/free",
    ],
    "project_folder": "workspace/test-project",
    "timeout": 60,
    "max_history": 30,
    "max_rounds": 6,
    "stream": True,
    "agent": False,
    "mcp": {
        "servers": {
            "demo": {
                "command": "{python}",
                "args": ["{root}/mcp_servers/demo_server.py"],
                "enabled": True,
                "timeout": 30,
            },
        },
        "max_prompt_tools": 60,
        "prompt_description_chars": 100,
    },
}


def _rotate_log():
    """Keep error.log small: shift error.log.N and start a fresh file."""
    try:
        if not os.path.isfile(LOG_FILE) or os.path.getsize(LOG_FILE) < LOG_MAX_BYTES:
            return
        for number in range(LOG_KEEP, 1, -1):
            old = f"{LOG_FILE}.{number - 1}"
            if os.path.isfile(old):
                os.replace(old, f"{LOG_FILE}.{number}")
        os.replace(LOG_FILE, LOG_FILE + ".1")
    except OSError:
        pass


def log_error(where: str, error: object = None) -> None:
    """Save an error to logs/error.log. This function never crashes."""
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        _rotate_log()
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {where}\n")
            if isinstance(error, BaseException):
                f.write("".join(traceback.format_exception(
                    type(error), error, error.__traceback__)))
            elif error:
                f.write(f"{error}\n")
            f.write("\n")
    except Exception:
        pass


NUMERIC_KEYS = {"timeout": 60, "max_history": 30, "max_rounds": 6,
                "context_limit": 128000, "max_file_chars": 8000}


def _check_config(config):
    """Fix bad values, so a broken config.json cannot crash the app."""
    for key, default in DEFAULT_CONFIG.items():
        value = config.get(key)
        if isinstance(default, list):
            good = isinstance(value, list) and all(isinstance(v, str) for v in value)
        elif isinstance(default, dict):
            good = isinstance(value, dict)
        else:
            good = isinstance(value, type(default))
        if not good:
            log_error("load_config", f"{key}: bad value {value!r}, using default")
            config[key] = default
    for key, fallback in NUMERIC_KEYS.items():
        if key not in config:
            continue
        try:
            number = int(config[key])
            if number <= 0:
                raise ValueError
            config[key] = number
        except (TypeError, ValueError):
            log_error("load_config", f"{key}: not a positive number, using {fallback}")
            config[key] = fallback
    limits = config.get("usage_limits")
    if limits is not None and not isinstance(limits, dict):
        log_error("load_config", "usage_limits: not a dict, ignored")
        config.pop("usage_limits")
    return config


def load_config() -> dict:
    """Read config.json. Missing keys use the defaults."""
    config = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            config.update(data)
        else:
            log_error("load_config", "config.json is not a JSON object")
    except FileNotFoundError:
        save_config(config)
    except Exception as error:
        log_error("load_config", error)
    if not config.get("models"):
        config["models"] = list(DEFAULT_CONFIG["models"])
    return _check_config(config)


def save_config(config: dict) -> None:
    """Write config.json."""
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
            f.write("\n")
    except Exception as error:
        log_error("save_config", error)


def env_file() -> str:
    """Where the .env file is.

    Order: EXPOSURE_ENV_FILE, then ~/.exposure/.env (outside Dropbox),
    then the old project folder .env.
    """
    override = os.environ.get("EXPOSURE_ENV_FILE", "").strip()
    if override:
        return os.path.expanduser(override)
    if os.path.isfile(HOME_ENV_FILE):
        return HOME_ENV_FILE
    return ENV_FILE


def load_env() -> None:
    """Read the .env file (KEY=value lines) into environment variables."""
    try:
        with open(env_file(), "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and value:
                    os.environ.setdefault(key, value)
    except FileNotFoundError:
        pass
    except Exception as error:
        log_error("load_env", error)
