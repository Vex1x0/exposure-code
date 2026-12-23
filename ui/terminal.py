"""Terminal UI: clean chat, code blocks, tool lines, input and footer.

Every line of output goes through _emit(). The classic terminal prints it;
the Textual app installs a sink with set_sink() so the same text lands in
the chat pane instead of stdout.
"""
import difflib
import os
import re
import shutil
import sys
import textwrap
import threading
from contextlib import contextmanager

from ui.colors import (
    AMBER,
    BG_DARK,
    BOLD,
    DARK,
    GREEN,
    GREY,
    RED,
    RESET,
    WHITE,
    YELLOW,
    paint,
    readline_safe,
)

try:
    import readline  # noqa: F401  (gives arrow keys and history in input())
except ImportError:
    pass

MAX_DIFF_LINES = 200
UNICODE = os.name != "nt" or "utf" in (getattr(sys.stdout, "encoding", "") or "").lower()

_model = ""
_session = ""
_tokens = 0

# The UI sink: when set, output goes there instead of stdout.
_SINK = None

KEYWORDS = {
    "and", "as", "assert", "async", "await", "break", "class", "continue",
    "def", "del", "elif", "else", "except", "False", "finally", "for", "from",
    "global", "if", "import", "in", "is", "lambda", "None", "nonlocal", "not",
    "or", "pass", "raise", "return", "self", "True", "try", "while", "with",
    "yield",
}

TOKEN_RE = re.compile(
    r"(#.*$)"
    r"|('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")"
    r"|\b([A-Za-z_]\w*)\b"
    r"|\b(\d+)\b"
)

FENCE_RE = re.compile(r"```[^\n]*\n(.*?)```", re.S)


def set_sink(sink) -> None:
    """Send all terminal output to a UI sink (None = normal terminal)."""
    global _SINK
    _SINK = sink


def get_sink():
    """The current UI sink, or None."""
    return _SINK


def _emit(text: str = "") -> None:
    """One line of output: the UI sink when set, else stdout."""
    sink = _SINK
    if sink is not None and hasattr(sink, "write"):
        return sink.write(str(text))
    print(text)


def g(unicode_text, ascii_text):
    """Use the unicode text when the terminal can show it, else the ascii text."""
    return unicode_text if UNICODE else ascii_text


def clear_screen():
    if _SINK is not None and hasattr(_SINK, "clear_screen"):
        return _SINK.clear_screen()
    os.system("cls" if os.name == "nt" else "clear")


def width():
    """Current terminal width (read again on every draw, so resizing works)."""
    return max(40, shutil.get_terminal_size((80, 24)).columns)


def short_path(path):
    """Show a path with ~ for the home folder and forward slashes."""
    home = os.path.expanduser("~")
    if home and path.startswith(home):
        path = "~" + path[len(home):]
    return path.replace("\\", "/")


def fit(text, room):
    """Cut text from the left so it fits in room characters."""
    if room <= 0:
        return ""
    if len(text) <= room:
        return text
    if room <= 3:
        return text[-room:]
    return "..." + text[-(room - 3):]


def cut(text, room):
    """Cut text from the right so it fits in room characters."""
    if room <= 0:
        return ""
    if len(text) <= room:
        return text
    if room <= 3:
        return text[:room]
    return text[:room - 3] + "..."


def project_path():
    """The project folder, or the current folder if tools is not ready."""
    try:
        from tools import get_root
        return get_root()
    except Exception:
        return os.getcwd()


def set_model(name):
    """Remember the model for the footer."""
    global _model
    _model = str(name or "")
    if _SINK is not None and hasattr(_SINK, "set_model"):
        _SINK.set_model(_model)


def set_session(name):
    """Remember the session for the top bar."""
    global _session
    _session = str(name or "")
    if _SINK is not None and hasattr(_SINK, "set_session"):
        _SINK.set_session(_session)


def add_tokens(text):
    """Rough token count (about 4 characters per token)."""
    global _tokens
    _tokens += max(1, len(str(text)) // 4)


def token_count():
    return _tokens


def reset_tokens():
    global _tokens
    _tokens = 0


@contextmanager
def thinking(label="thinking..."):
    """Show a small spinner while a request runs (only in a real terminal).

    Yields a stop() function, so the caller can end the spinner at the
    first streamed token. It is None when there is no spinner.
    """
    if _SINK is not None and hasattr(_SINK, "thinking"):
        with _SINK.thinking(label) as handle:
            yield handle
        return
    if not sys.stdout.isatty():
        yield None
        return
    stop = threading.Event()

    def spin():
        frames = "|/-\\"
        index = 0
        while not stop.is_set():
            sys.stdout.write("\r" + paint(frames[index % 4] + " " + label, YELLOW))
            sys.stdout.flush()
            index += 1
            stop.wait(0.12)
        sys.stdout.write("\r" + " " * (len(label) + 2) + "\r")
        sys.stdout.flush()

    thread = threading.Thread(target=spin, daemon=True)
    thread.start()
    try:
        yield stop.set
    finally:
        stop.set()
        thread.join()


def top_bar(folder, model, session=None):
    """EXPOSURE CODE | session | folder | model | LIVE."""
    if _SINK is not None:
        return  # the Textual screen draws its own bar
    w = width()
    brand, live, sep = "EXPOSURE CODE", "LIVE", " | "
    if session is None:
        session = _session
    session = cut(str(session or "New chat"), 28)
    fixed = len(brand) + len(live) + len(session) + len(sep) * 4
    room = w - fixed
    if room >= 20:
        model_room = max(8, min(len(model), room // 2))
        path_room = max(8, room - model_room)
        path = fit(short_path(folder), path_room)
        model = cut(model, model_room)
        line = (paint(brand, BOLD + YELLOW) + paint(sep, DARK)
                + paint(session, BOLD + GREEN) + paint(sep, DARK)
                + paint(path, GREY) + paint(sep, DARK)
                + paint(model, WHITE) + paint(sep, DARK)
                + paint(live, GREEN))
    elif room >= 8:
        path = fit(short_path(folder), room)
        line = (paint(brand, BOLD + YELLOW) + paint(sep, DARK)
                + paint(session, BOLD + GREEN) + paint(sep, DARK)
                + paint(path, GREY) + paint(sep, DARK)
                + paint(live, GREEN))
    else:
        line = (paint(brand, BOLD + YELLOW) + paint(sep, DARK)
                + paint(session, BOLD + GREEN) + paint(sep, DARK)
                + paint(live, GREEN))
    _emit(line)


def _model_noise(text):
    """True for model fallback lines. They are already saved in logs/error.log."""
    text = str(text)
    return "Trying next model" in text or text.startswith("model: ")


def info(text):
    if _model_noise(text):
        return
    _emit(paint(text, YELLOW))


def dim(text):
    _emit(paint(text, GREY))


def ok(text):
    _emit(paint("OK ", BOLD + GREEN) + paint(text, GREEN))


def warn(text):
    _emit(paint("! ", BOLD + YELLOW) + paint(text, YELLOW))


def error(text):
    if _model_noise(text):
        return
    _emit(paint("ERROR ", BOLD + RED) + paint(str(text), RED))


def raw(text: str = "") -> None:
    """Plain line without styling (tables, file contents, command output)."""
    _emit(str(text))


def delta(text: str) -> None:
    """A streamed answer piece, without a newline."""
    if _SINK is not None and hasattr(_SINK, "delta"):
        return _SINK.delta(text)
    sys.stdout.write(str(text))
    sys.stdout.flush()


def stream_done(text: str = "") -> None:
    """The stream ended. The terminal adds a newline; a UI may redraw."""
    if _SINK is not None and hasattr(_SINK, "stream_done"):
        return _SINK.stream_done(str(text))
    sys.stdout.write("\n")
    sys.stdout.flush()


def action(text):
    """Small tool line: READ file.py, EDIT file.py, RUN command."""
    if _SINK is not None and hasattr(_SINK, "action"):
        _SINK.action(str(text))
    parts = str(text).split(maxsplit=1)
    kind = parts[0].upper() if parts else ""
    rest = parts[1] if len(parts) > 1 else ""
    _emit(paint("  " + kind, BOLD + YELLOW)
          + paint((" " + rest) if rest else "", GREY))


def status(brain, model):
    """Show the model that answered, in one short line."""
    _emit(paint(f"  {model}", DARK))


def wrap_lines(text, room):
    """Wrap text into lines that fit in room characters."""
    lines = []
    for line in str(text).splitlines():
        if not line.strip():
            lines.append("")
            continue
        lines.extend(textwrap.wrap(line, width=max(10, room),
                                   replace_whitespace=False) or [""])
    return lines


def user(text):
    """User message: YOU: label, then the message."""
    add_tokens(text)
    if _SINK is not None and hasattr(_SINK, "user"):
        return _SINK.user(text)
    _emit()
    _emit(paint("YOU:", BOLD + YELLOW))
    for line in wrap_lines(text, width() - 2):
        _emit(paint(line, WHITE))


def highlight(line):
    """Small syntax color: keywords yellow, strings green, comments grey."""
    out = []
    pos = 0
    for match in TOKEN_RE.finditer(line):
        out.append(WHITE + line[pos:match.start()])
        if match.group(1):
            out.append(GREY + match.group(1))
        elif match.group(2):
            out.append(GREEN + match.group(2))
        elif match.group(3):
            word = match.group(3)
            out.append(((BOLD + YELLOW) if word in KEYWORDS else WHITE) + word)
        else:
            out.append(YELLOW + match.group(4))
        pos = match.end()
    out.append(WHITE + line[pos:])
    return "".join(out)


def code_block(code):
    """Dark grey code block."""
    w = width()
    for line in code.rstrip("\n").splitlines():
        pad = " " * max(0, w - 4 - len(line))
        _emit("  " + BG_DARK + highlight(line) + pad + RESET)


def split_parts(text):
    """Split an AI answer into ("text", ...) and ("code", ...) parts."""
    pos = 0
    for match in FENCE_RE.finditer(text):
        yield "text", text[pos:match.start()]
        yield "code", match.group(1)
        pos = match.end()
    yield "text", text[pos:]


def ai(text):
    """AI message: EXPOSURE: label, then the answer."""
    add_tokens(text)
    if _SINK is not None and hasattr(_SINK, "ai"):
        return _SINK.ai(text)
    _emit()
    _emit(paint("EXPOSURE:", BOLD + YELLOW))
    for kind, part in split_parts(text):
        if kind == "code":
            code_block(part)
            continue
        for line in wrap_lines(part.strip("\n"), width() - 2):
            _emit(paint(line, WHITE))
    _emit()


def footer():
    """Small grey footer: model name | /help."""
    if _SINK is not None:
        return
    w = width()
    line = f"{_model or '?'} | /help"
    _emit(paint("  " + fit(line, w - 2), DARK))


def prompt():
    """Ask for a chat line with the minimal input prompt."""
    if _SINK is not None and hasattr(_SINK, "prompt"):
        return _SINK.prompt()
    w = width()
    _emit(paint(fit("Ask anything... /help for commands", w - 2), GREY))
    text = input(readline_safe(paint("> ", BOLD + YELLOW)))
    if not sys.stdin.isatty():
        _emit()  # piped input does not echo the Enter key
    footer()
    return text


def ask_text(label):
    """Ask the user a question and return the answer."""
    if _SINK is not None and hasattr(_SINK, "ask_text"):
        return _SINK.ask_text(label)
    return input(readline_safe(paint(label, BOLD + YELLOW)))


def ask_yes_no(question):
    """Ask y/n. Default is no. Ctrl+C or no input counts as no."""
    if _SINK is not None and hasattr(_SINK, "ask_yes_no"):
        return _SINK.ask_yes_no(question)
    try:
        answer = input(readline_safe(paint(f"{question} [y/N]: ", BOLD + YELLOW)))
    except (EOFError, KeyboardInterrupt):
        _emit()
        return False
    return answer.strip().lower() in ("y", "yes")


def show_diff(old, new, name):
    """Print a colored diff: green added lines, red removed lines."""
    lines = list(difflib.unified_diff(
        old.splitlines(), new.splitlines(),
        fromfile="a/" + name, tofile="b/" + name, lineterm="", n=2))
    if not lines:
        dim("(no changes)")
        return
    for number, line in enumerate(lines):
        if number >= MAX_DIFF_LINES:
            dim(f"... diff cut, {len(lines) - MAX_DIFF_LINES} more lines")
            break
        if line.startswith("+++") or line.startswith("---"):
            _emit(paint(line, BOLD + YELLOW))
        elif line.startswith("+"):
            _emit(paint(line, GREEN))
        elif line.startswith("-"):
            _emit(paint(line, RED))
        elif line.startswith("@@"):
            _emit(paint(line, AMBER))
        else:
            _emit(paint(line, GREY))
