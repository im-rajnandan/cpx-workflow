from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from cpx.browser import browse, saved_output, snapshot
from cpx.common import CpxError, atomic_write, lock, write_json
from cpx.judge import test_source
from cpx.presentation import Cards, card, cells
from cpx.storage import data_dir
from test_cpx import Workspace


class PresentationTests(unittest.TestCase):
    def test_cards_fit_narrow_and_wide_panels_with_unicode(self):
        test = {"id": "sample-1", "input": "演算🙂" * 100, "output": "42\n"}
        report = {"verdict": "WA", "seconds": 0.003, "reason": "Token 1: expected 42, received 41"}
        for width in (12, 18, 42, 80, 100):
            rows = card(test, report, "41\n", "", width)
            with self.subTest(width=width):
                self.assertTrue(all(cells(text) <= width for _, text in rows))
                self.assertTrue(rows[0][1].startswith("╭"))
                self.assertTrue(rows[-1][1].endswith("╯"))

    def test_passing_case_includes_input_expected_and_actual(self):
        test = {"id": "sample-1", "input": "1 2\n", "output": "3\n"}
        report = {"verdict": "AC", "seconds": 0.003, "reason": ""}
        content = "\n".join(text for _, text in card(test, report, "3\n", "", 44))
        for value in ("sample-1", "AC", "INPUT", "1 2", "EXPECTED", "ACTUAL", "3.0 ms"):
            self.assertIn(value, content)

    def test_program_control_sequences_cannot_escape_card(self):
        test = {"id": "sample-1", "input": "\x1b]52;clipboard\a", "output": ""}
        content = "\n".join(text for _, text in card(test, None, None, "\x1b[2J", 44))
        self.assertNotIn("\x1b", content)
        self.assertNotIn("\a", content)
        self.assertIn("(empty)", content)
        self.assertIn("NOT RUN", content)

    def test_run_cards_show_every_line_of_ordinary_cases(self):
        test = {"id": "sample-1", "input": "".join(f"input-{i}\n" for i in range(12)),
                "output": "".join(f"expected-{i}\n" for i in range(12))}
        actual = "".join(f"actual-{i}\n" for i in range(12))
        report = {"verdict": "WA", "seconds": 0.01, "reason": ""}
        for width in (44, 100):
            stream = io.StringIO()
            Cards(stream=stream, width=width, color=False).test(test, report, actual, "")
            output = stream.getvalue()
            for i in range(12):
                for label in ("input", "expected", "actual"):
                    self.assertIn(f"{label}-{i}", output)
            self.assertNotIn("more in test browser", output)

    def test_large_output_has_bounded_preview_and_plain_mode(self):
        test = {"id": "sample-1", "input": "a\n" * 10000, "output": "b" * 1000000}
        report = {"verdict": "OLE", "seconds": 0.1, "reason": "Output limit exceeded"}
        stream = io.StringIO()
        view = Cards(stream=stream, width=44, color=False)
        view.start("Demo", 1, "release"); view.compilation(0.1, [])
        view.test(test, report, "c" * 1000000, ""); view.finish(0, 1)
        output = stream.getvalue()
        self.assertLess(len(output), 40000)
        self.assertNotIn("\x1b", output)
        self.assertIn("0/1 samples passed", output)
        self.assertIn("more in test browser", output)


class BrowserDataTests(Workspace):
    def test_browse_cases_before_running_and_reject_non_tty(self):
        source = self.imported()
        problem, tests, reports = snapshot(source)
        self.assertEqual(len(tests), 2)
        self.assertEqual(reports, {})
        self.assertEqual(saved_output(source, tests[0], reports), (None, None, ""))
        with patch("sys.stdin.isatty", return_value=False):
            with self.assertRaisesRegex(CpxError, "interactive terminal"):
                browse(self.cfg, source)

    def test_crlf_saved_case_matches_bytes_and_edited_test_is_not_current(self):
        source = self.imported()
        test = {"id": "sample-1", "input": "1 2\r\n", "output": "3\r\n"}
        report = {"id": "sample-1", "verdict": "AC", "seconds": 0.01}
        prefix = data_dir(source) / "results/sample-1"
        for suffix, value in ((".in", test["input"]), (".expected", test["output"]), (".actual", "3\r\n"), (".stderr", "")):
            atomic_write(prefix.with_suffix(suffix), value.encode())
        self.assertEqual(saved_output(source, test, {"sample-1": report})[0], report)
        test["output"] = "99\n"
        self.assertEqual(saved_output(source, test, {"sample-1": report}), (None, None, ""))

    def test_pretty_judging_preserves_verdict_and_saved_data(self):
        source = self.imported()
        output = io.StringIO()
        with redirect_stdout(output), patch("cpx.judge.interactive_output", return_value=True):
            status = test_source(self.cfg, source)
        self.assertEqual(status, 0, output.getvalue())
        self.assertIn("EXPECTED", output.getvalue())
        self.assertIn("ACTUAL", output.getvalue())
        self.assertIn("2/2 samples passed", output.getvalue())
        saved = json.loads((data_dir(source) / "last.json").read_text())
        self.assertTrue(all(t["verdict"] == "AC" for t in saved["tests"]))
        source.write_text("malformed C++")
        output = io.StringIO()
        with redirect_stdout(output), patch("cpx.judge.interactive_output", return_value=True):
            status = test_source(self.cfg, source)
        self.assertEqual(status, 2)
        self.assertIn("COMPILATION ERROR", output.getvalue())
        self.assertNotIn("samples passed", output.getvalue())

    def test_browser_does_not_hold_source_lock_and_handles_keys(self):
        source = self.imported()
        import curses
        class Screen:
            keys = iter([curses.KEY_RIGHT, curses.KEY_DOWN, ord("r"), ord("q")])
            def getmaxyx(self): return 38, 44
            def erase(self): pass
            def keypad(self, value): pass
            def addstr(self, *args): pass
            def refresh(self): pass
            def getch(self): return next(self.keys)
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
             patch("curses.wrapper", side_effect=lambda f: f(Screen())), patch("curses.has_colors", return_value=False), \
             patch("curses.curs_set"):
            with lock(data_dir(source) / "operation.lock"):
                browse(self.cfg, source)


if __name__ == "__main__":
    unittest.main()
