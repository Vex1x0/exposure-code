"""Standalone tests for splash.py (no real terminal needed)."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import splash  # noqa: E402

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
POS_RE = re.compile(r"\x1b\[(\d+);1H")


def strip(text):
    return ANSI_RE.sub("", text)


def rows_of(frame):
    """Map 1-based terminal row -> visible text on that row."""
    matches = list(POS_RE.finditer(frame))
    rows = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(frame)
        rows[int(match.group(1))] = strip(frame[match.end():end])
    return rows


def main():
    # 1. Loads custom ASCII from assets/logo.txt and reveals it line by line.
    logo_lines, compact = splash.load_logo(width=120, path=splash.LOGO_FILE)
    assert not compact
    assert len(logo_lines) >= 3
    assert logo_lines[0].startswith("███  ███"), logo_lines[0]
    # spaces preserved (leading spaces on last line in sample)
    assert any(line.startswith("  ") for line in logo_lines), logo_lines

    early = rows_of(splash.render_frame(0.0, 120, 30, logo_lines=logo_lines,
                                        colors=splash._theme_colors("Tokyo Night")))
    mid = rows_of(splash.render_frame(0.35, 120, 30, logo_lines=logo_lines,
                                      colors=splash._theme_colors("Tokyo Night")))
    full = rows_of(splash.render_frame(1.2, 120, 30, logo_lines=logo_lines,
                                       colors=splash._theme_colors("Tokyo Night")))
    top = max(1, (30 - (len(logo_lines) + 3)) // 2 + 1)
    visible_early = [v for k, v in early.items() if top <= k < top + len(logo_lines) and v.strip()]
    visible_mid = [v for k, v in mid.items() if top <= k < top + len(logo_lines) and v.strip()]
    visible_full = [v.rstrip() for k, v in sorted(full.items()) if top <= k < top + len(logo_lines)]
    assert 1 <= len(visible_early) <= len(logo_lines)
    assert len(visible_mid) >= len(visible_early)
    # full frame contains the real logo content
    joined = "\n".join(visible_full)
    assert "███" in joined and "▀██▀" in joined
    print("1. custom ASCII loaded + line reveal: PASS")

    # 2. Truecolor/theme color present + subtitle/byline fade + spinner.
    frame = splash.render_frame(1.2, 120, 30, logo_lines=logo_lines,
                                colors=splash._theme_colors("Tokyo Night"))
    assert re.search(r"\x1b\[38;2;\d+;\d+;\d+m", frame), "truecolor missing"
    assert splash.SUBTITLE in strip(frame)
    assert splash.BYLINE in strip(frame)
    early_frame = splash.render_frame(0.2, 120, 30, logo_lines=logo_lines,
                                      colors=splash._theme_colors("Tokyo Night"))
    assert splash.SUBTITLE not in strip(early_frame)
    spinner_seen = set()
    for step in range(16):
        text = strip(splash.render_frame(step * 0.15, 120, 30, logo_lines=logo_lines,
                                         colors=splash._theme_colors("Tokyo Night")))
        spinner_seen.update(ch for ch in splash.SPINNER if ch in text)
    assert spinner_seen == set(splash.SPINNER)
    print("2. theme color + subtitle/byline fade + spinner: PASS")

    # 3. Centering + resize safe.
    for width, height in [(120, 30), (100, 24), (90, 20)]:
        frame = rows_of(splash.render_frame(1.5, width, height, logo_lines=logo_lines,
                                            colors=splash._theme_colors("Tokyo Night")))
        row = max(1, (height - (len(logo_lines) + 3)) // 2 + 1)
        # top logo row is centered by its own width
        line0 = frame[row]
        assert "███" in line0
        left = len(line0) - len(line0.lstrip(" "))
        assert left == max(0, (width - len(logo_lines[0])) // 2)
    print("3. centered + resize safe: PASS")

    # 4. Small terminal / too-wide logo fallback.
    small_lines, compact = splash.load_logo(width=20, path=splash.LOGO_FILE)
    assert compact and small_lines == [splash.FALLBACK]
    frame = rows_of(splash.render_frame(1.0, 30, 10, logo_lines=[splash.FALLBACK],
                                        colors=splash._theme_colors("Tokyo Night"), compact=True))
    assert len(frame) == 1
    assert list(frame.values())[0].strip() == splash.FALLBACK
    print("4. small/too-wide fallback to VEX CLI: PASS")

    # 5. play() clean/cursor/skip/timer.
    clock = [0.0]
    writes = []

    def fake_sleep(dt):
        clock[0] += dt

    splash.play(key_pressed=lambda: False, size=lambda: (120, 30),
                sleep=fake_sleep, monotonic=lambda: clock[0], write=writes.append,
                theme_name="Tokyo Night", logo_path=splash.LOGO_FILE)
    assert clock[0] <= splash.DURATION + 1e-9
    assert writes[0] == splash.HIDE_CURSOR + splash.HOME + splash.CLEAR
    assert writes[-1] == splash.HOME + splash.CLEAR + splash.RESET + splash.SHOW_CURSOR
    print("5. play() clear + cursor restore + <=2s: PASS")

    clock = [0.0]
    writes = []
    splash.play(key_pressed=lambda: clock[0] >= 0.1, size=lambda: (120, 30),
                sleep=fake_sleep, monotonic=lambda: clock[0], write=writes.append,
                theme_name="Tokyo Night", logo_path=splash.LOGO_FILE)
    assert clock[0] < 0.25
    assert writes[-1].endswith(splash.SHOW_CURSOR)
    print("6. any-key skip: PASS")

    # 7. Missing logo file falls back.
    missing, compact = splash.load_logo(width=120, path="nope-missing-logo.txt")
    assert compact and missing == [splash.FALLBACK]
    print("7. missing/empty logo fallback: PASS")

    print("SPLASH PASS")


if __name__ == "__main__":
    main()
