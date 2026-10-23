"""Small terminal layouts; no UI framework, timers, or background polling."""
from __future__ import annotations

import os
import shutil
import sys
import unicodedata
from typing import TextIO

from .common import display

RGB = {"accent": (180, 190, 254), "good": (166, 227, 161), "bad": (243, 139, 168),
       "muted": (127, 132, 156), "text": (205, 214, 244), "warn": (249, 226, 175)}


def cells(text: str) -> int:
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def crop(text: str, width: int) -> str:
    out, size = [], 0
    for char in text:
        step = cells(char)
        if size + step > width:
            break
        out.append(char); size += step
    return "".join(out)


def fit(text: str, width: int) -> str:
    text = crop(text, max(0, width))
    return text + " " * max(0, width - cells(text))


def wrap(text: str, width: int) -> list[str]:
    width = max(1, width)
    result = []
    for line in text.split("\n"):
        current, size = [], 0
        for char in line:
            step = cells(char)
            if step > width:
                char, step = "?", 1
            if size + step > width:
                result.append("".join(current)); current, size = [], 0
            current.append(char); size += step
        result.append("".join(current))
    return result


def safe(value: str, limit: int = 12000) -> str:
    return display(value, limit).expandtabs(4)


def text_lines(value: str, width: int, maximum: int | None = None) -> list[str]:
    lines = wrap(safe(value.rstrip("\n")) if value else "(empty)", width)
    if maximum is not None and len(lines) > maximum:
        return lines[:maximum] + ["… large field; more in test browser"]
    return lines


def card(test: dict, report: dict | None, actual: str | None, stderr: str, width: int,
         *, preview: bool = True) -> list[tuple[str, str]]:
    """Return (tone, text) rows whose visible widths never exceed the viewport."""
    width = max(12, min(width, 120))
    inside = width - 4
    # Ordinary samples should be readable directly after running. Only very
    # large fields need a cap to avoid flooding the terminal scrollback.
    maximum = 200 if preview else None
    verdict = report["verdict"] if report else "NOT RUN"
    tone = "good" if verdict == "AC" else "muted" if report is None else "bad"
    timing = f" · {report['seconds'] * 1000:.1f} ms" if report else ""
    title = f" {test['id']}  {verdict}{timing} "
    heading = crop(safe(title), width - 2)
    rows = [(tone, "╭" + heading + "─" * max(0, width - 2 - cells(heading)) + "╮")]

    def line(text="", color="text"):
        rows.append((color, "│ " + fit(text, inside) + " │"))

    def section(label: str, value: str, color="text"):
        line(label, "accent")
        for text in text_lines(value, inside, maximum):
            line(text, color)

    section("INPUT", test["input"])
    line()
    if inside >= 58:
        left = (inside - 3) // 2
        right = inside - left - 3
        line(fit("EXPECTED", left) + " │ " + fit("ACTUAL", right), "accent")
        expected_lines = text_lines(test["output"], left, maximum)
        actual_lines = text_lines(actual if actual is not None else "Not run yet", right, maximum)
        for i in range(max(len(expected_lines), len(actual_lines))):
            a = expected_lines[i] if i < len(expected_lines) else ""
            b = actual_lines[i] if i < len(actual_lines) else ""
            line(fit(a, left) + " │ " + fit(b, right), tone if verdict != "AC" else "text")
    else:
        section("EXPECTED", test["output"])
        line()
        section("ACTUAL", actual if actual is not None else "Not run yet", tone)
    if report and report.get("reason"):
        line()
        section("FIRST DIFFERENCE" if verdict == "WA" else "DETAILS", report["reason"], "bad")
    if stderr:
        line()
        section("STDERR", stderr, "warn")
    rows.append(("muted", "╰" + "─" * (width - 2) + "╯"))
    return rows


class Cards:
    def __init__(self, *, stream: TextIO | None = None, width: int | None = None, color: bool | None = None):
        self.stream = stream or sys.stdout
        self.width = max(12, min(width or shutil.get_terminal_size((76, 30)).columns - 2, 100))
        self.color = (self.stream.isatty() and not os.environ.get("NO_COLOR")) if color is None else color

    def emit(self, text: str = "", tone: str = "text"):
        if self.color:
            r, g, b = RGB[tone]
            text = f"\x1b[38;2;{r};{g};{b}m{text}\x1b[0m"
        print(text, file=self.stream, flush=True)

    def start(self, title: str, count: int, profile: str):
        # Clear only on a user-requested run; no animation or redraw loop.
        if self.color:
            self.stream.write("\x1b[2J\x1b[H")
        self.emit("CPX  /  SAMPLE TESTS", "accent")
        for line in wrap(safe(title, 1000), self.width):
            self.emit(line)
        self.emit(f"{count} cases · {profile} · GCC 15", "muted")
        self.emit("─" * self.width, "muted")
        self.emit("Compiling…", "muted")

    def compilation(self, seconds: float, diagnostics: list[str]):
        self.emit(f"✓ Compilation OK · {seconds:.2f}s", "good")
        if diagnostics:
            for text in diagnostics:
                for line in text_lines(text, self.width):
                    self.emit(line, "warn")
        self.emit()

    def test(self, test: dict, report: dict, actual: str, stderr: str):
        for tone, line in card(test, report, actual, stderr, self.width):
            self.emit(line, tone)
        self.emit()

    def finish(self, passed: int, count: int):
        self.emit("─" * self.width, "muted")
        self.emit(f"{'✓' if passed == count else '×'} {passed}/{count} samples passed", "good" if passed == count else "bad")
        self.emit("Ctrl+Option+V  inspect cases", "muted")

    def error(self, message: str):
        self.emit("COMPILATION ERROR", "bad")
        for line in text_lines(message, self.width):
            self.emit(line, "bad")


def interactive_output() -> bool:
    return bool(sys.stdout.isatty() and os.environ.get("TERM") != "dumb")
