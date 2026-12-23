"""ANSI colors: black and yellow hacker style for EXPOSURE CODE."""
import os
import re

if os.name == "nt":
    os.system("")  # turns on ANSI colors in the Windows terminal

YELLOW = "\033[38;5;220m"      # bright hacker yellow
AMBER = "\033[38;5;178m"       # softer yellow for borders
WHITE = "\033[38;5;252m"
GREY = "\033[38;5;245m"
DARK = "\033[38;5;240m"
GREEN = "\033[38;5;114m"
RED = "\033[38;5;203m"
BLACK = "\033[30m"
ON_YELLOW = "\033[43m\033[30m"  # black text on a yellow bar
BG_DARK = "\033[48;5;236m"     # dark grey background for code blocks
BOLD = "\033[1m"
RESET = "\033[0m"

# Old names kept so older code keeps working
ACCENT = YELLOW
ACCENT_BOLD = BOLD + YELLOW
TEXT = WHITE
MUTED = GREY
SUBTLE = DARK
BAR = AMBER
GRAY = GREY


def paint(text, color):
    """Return text in a color."""
    return f"{color}{text}{RESET}"


def readline_safe(text):
    """Wrap color codes so the cursor stays correct inside input()."""
    if os.name == "nt":
        return text
    return re.sub(r"(\033\[[0-9;]*m)", "\001\\1\002", text)
