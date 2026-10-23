"""An on-demand, event-driven test browser built on the system curses library."""
from __future__ import annotations

import sys
from pathlib import Path

from .common import CpxError, atomic_write, read_json
from .config import Config
from .importer import open_editor
from .presentation import card, crop, safe, wrap
from .storage import data_dir, load_problem, load_tests


def snapshot(source: Path) -> tuple[dict, list[dict], dict]:
    problem = load_problem(source)
    tests = load_tests(source, problem)
    if not tests:
        raise CpxError("No test cases. Import the problem or add a custom test first.")
    path = data_dir(source) / "last.json"
    report = read_json(path) if path.exists() else {"tests": []}
    return problem, tests, {r["id"]: r for r in report["tests"]}


def saved_output(source: Path, test: dict, reports: dict) -> tuple[dict | None, str | None, str]:
    report = reports.get(test["id"])
    if report is None:
        return None, None, ""
    prefix = data_dir(source) / "results" / test["id"]
    try:
        # The case may have been edited/reimported since the last run.
        if prefix.with_suffix(".in").read_bytes() != test["input"].encode() or prefix.with_suffix(".expected").read_bytes() != test["output"].encode():
            return None, None, ""
        def preview(suffix):
            with prefix.with_suffix(suffix).open("rb") as file:
                value = file.read(12001)
            return value[:12000].decode(errors="replace") + ("\n… truncated; full data in results/" if len(value) > 12000 else "")
        return report, preview(".actual"), preview(".stderr")
    except FileNotFoundError:
        return None, None, ""


def browse(cfg: Config, source: Path):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise CpxError("The test browser needs an interactive terminal; use cpx show for plain output")
    import curses  # Lazy: normal judging never imports a terminal UI library.

    def screen(stdscr):
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        stdscr.keypad(True)
        colors = {name: 0 for name in ("text", "muted", "accent", "good", "bad", "warn")}
        if curses.has_colors():
            curses.start_color(); curses.use_default_colors()
            for pair, (name, color) in enumerate((("text", 252), ("muted", 244), ("accent", 147), ("good", 151), ("bad", 211), ("warn", 223)), 1):
                curses.init_pair(pair, color if curses.COLORS >= 256 else {"text": 7, "muted": 7, "accent": 4, "good": 2, "bad": 1, "warn": 3}[name], -1)
                colors[name] = curses.color_pair(pair)
        problem, tests, reports = snapshot(source)
        selected = next((i for i, t in enumerate(tests) if reports.get(t["id"], {}).get("verdict") not in {None, "AC"}), 0)
        offset, notice = 0, "Saved results · r refreshes after a run"
        layouts = {}
        while True:
            height, width = stdscr.getmaxyx()
            stdscr.erase()
            def draw(y, text, tone="text"):
                if 0 <= y < height:
                    try:
                        stdscr.addstr(y, 1, crop(text, max(0, width - 2)), colors[tone])
                    except curses.error:
                        pass  # Resizes and the lower-right cell can race a draw.
            draw(0, "CPX  /  TEST BROWSER", "accent")
            draw(1, safe(problem.get("name", source.stem), 1000))
            draw(2, notice, "muted")
            test = tests[selected]
            layout_key = selected, width
            if layout_key not in layouts:
                result, actual, stderr = saved_output(source, test, reports)
                if result is None:
                    reports.pop(test["id"], None)
                layouts[layout_key] = result, card(test, result, actual, stderr, max(12, width - 2), preview=False)
            result, content = layouts[layout_key]
            badges = "  ".join(f"{'›' if i == selected else ''}{i + 1}:{reports.get(t['id'], {}).get('verdict', '—')}" for i, t in enumerate(tests))
            badge_rows = wrap(badges, max(1, width - 2))[:3]
            for i, line in enumerate(badge_rows):
                draw(3 + i, line, "accent")
            top = 4 + len(badge_rows)
            available = max(1, height - top - 4)
            offset = max(0, min(offset, max(0, len(content) - available)))
            for i, (tone, line) in enumerate(content[offset:offset + available]):
                draw(top + i, line, tone)
            draw(height - 3, f"Case {selected + 1}/{len(tests)} · {offset + 1}–{min(offset + available, len(content))}/{len(content)} lines", "muted")
            draw(height - 2, "←/→ case  ↑/↓ scroll  1–9 select  c copy", "muted")
            draw(height - 1, "r refresh  e full files  q close", "muted")
            stdscr.refresh()
            key = stdscr.getch()  # Blocks while idle; no refresh timer or polling.
            if key in (ord("q"), 27):
                break
            if key in (curses.KEY_RIGHT, ord("n"), 9):
                selected = (selected + 1) % len(tests); offset = 0
            elif key in (curses.KEY_LEFT, ord("p"), curses.KEY_BTAB):
                selected = (selected - 1) % len(tests); offset = 0
            elif ord("1") <= key <= ord("9") and key - ord("1") < len(tests):
                selected = key - ord("1"); offset = 0
            elif key == curses.KEY_DOWN:
                offset += 1
            elif key == curses.KEY_UP:
                offset -= 1
            elif key == curses.KEY_NPAGE:
                offset += available
            elif key == curses.KEY_PPAGE:
                offset -= available
            elif key == curses.KEY_HOME:
                offset = 0
            elif key == curses.KEY_END:
                offset = len(content)
            elif key == ord("r"):
                problem, tests, reports = snapshot(source)
                selected = min(selected, len(tests) - 1); offset = 0
                layouts.clear()
                notice = "Refreshed saved results"
            elif key == curses.KEY_RESIZE:
                layouts.clear()
            elif key == ord("c"):
                import subprocess
                subprocess.run(["/usr/bin/pbcopy"], input=test["input"].encode(), check=True, timeout=5)
                notice = "Input copied"
            elif key == ord("e"):
                prefix = data_dir(source) / "view" / f"case-{selected + 1}"
                files = []
                values = [(".in", test["input"].encode()), (".expected", test["output"].encode())]
                if result:
                    values.append((".actual", (data_dir(source) / "results" / test["id"]).with_suffix(".actual").read_bytes()))
                    error_data = (data_dir(source) / "results" / test["id"]).with_suffix(".stderr").read_bytes()
                    if error_data:
                        values.append((".stderr", error_data))
                for suffix, value in values:
                    path = prefix.with_suffix(suffix)
                    atomic_write(path, value); files.append(path)
                open_editor(cfg, *files)
                notice = "Full case opened in Zed"
    try:
        curses.wrapper(screen)
    except curses.error as exc:
        raise CpxError(f"Terminal UI unavailable: {exc}. Use cpx show in this terminal instead.") from exc
