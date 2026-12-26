from __future__ import annotations

from contextlib import redirect_stdout, redirect_stderr
import copy
import http.client
import io
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from cpx.build import compile_source
from cpx.checkers import compare
from cpx.cli import main
from cpx.common import CpxError, digest, lock, write_json, display
from cpx.config import Config
from cpx.importer import import_problem, rename_problem, safe_name
from cpx.process import execute
from cpx.receiver import MAX_REQUEST, make_server
from cpx.storage import canonical_url, data_dir, load_problem, load_tests as read_tests, store_problem, validate_problem

PAYLOAD = {"name": "A. Sum", "group": "Codeforces - Test", "url": "https://codeforces.com/contest/900001/problem/A",
           "interactive": False, "timeLimit": 1000, "memoryLimit": 256,
           "tests": [{"input": "1 2\n", "output": "3\n"}, {"input": "-4 8\n", "output": "4\n"}],
           "testType": "single", "input": {"type": "stdin"}, "output": {"type": "stdout"},
           "batch": {"id": "test-batch", "size": 1}}
SUM = '#include <iostream>\nint main(){long long a,b;std::cin>>a>>b;std::cout<<a+b<<"\\n";}\n'


class Workspace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="cpx tests ")
        self.root = Path(self.tmp.name).resolve()
        self.template = self.root / "template.cpp"
        self.template.write_text(SUM)
        self.config_file = self.root / "config.json"
        write_json(self.config_file, {"root": str(self.root), "template": str(self.template),
                   "compiler": shutil.which("g++-16") or "g++-16", "editor": "/usr/bin/true"})
        self.cfg = Config(self.config_file)

    def tearDown(self):
        self.tmp.cleanup()

    def imported(self):
        return import_problem(self.cfg, copy.deepcopy(PAYLOAD), open_file=False)

    def cli(self, *args):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            code = main(["--config", str(self.config_file), *map(str, args)])
        return code, output.getvalue()


class CheckerTests(unittest.TestCase):
    def test_whitespace_unicode_crlf_missing_newline(self):
        self.assertTrue(compare("1\u20032\r\n".encode(), b" 1\n2")[0])

    def test_empty(self):
        self.assertTrue(compare(b"", b"\r\n ")[0])
        self.assertFalse(compare(b"1", b"")[0])

    def test_exact(self):
        self.assertFalse(compare(b"1\n", b"1", "exact")[0])
        self.assertIn("Byte", compare(b"a", b"b", "exact")[1])

    def test_float(self):
        self.assertTrue(compare(b"label 1.0000001", b"label 1", "float")[0])
        self.assertFalse(compare(b"1", b"1.01", "float")[0])
        self.assertFalse(compare(b"nan", b"nan", "float")[0])
        self.assertFalse(compare(b"inf", b"inf", "float")[0])

    def test_invalid_checker_and_tolerance(self):
        with self.assertRaises(CpxError): compare(b"", b"", "special")
        with self.assertRaises(CpxError): compare(b"", b"", abs_tol=float("nan"))

    def test_terminal_control_characters(self):
        self.assertNotIn("\x1b", display("\x1b]52;c;abc\a"))


class ImportTests(Workspace):
    def test_exact_template_and_samples(self):
        src = self.imported()
        self.assertEqual(src.read_bytes(), self.template.read_bytes())
        self.assertEqual(src.name, "A. Sum.cpp")
        p = load_problem(src)
        self.assertEqual(p["contestId"], "900001")
        self.assertEqual(p["problemIndex"], "A")
        self.assertEqual(len(read_tests(src, p)), 2)

    def test_reimport_preserves_code_custom_and_history(self):
        src = self.imported()
        src.write_text("my work")
        self.cli("add-test", src, "--input", self.template, "--expected", self.template)
        p = copy.deepcopy(PAYLOAD); p["tests"][0]["output"] = "changed"
        self.assertEqual(import_problem(self.cfg, p, open_file=False), src)
        self.assertEqual(src.read_text(), "my work")
        self.assertEqual(len(list((data_dir(src) / "history").glob("*.json"))), 2)
        self.assertEqual(len(read_tests(src, load_problem(src))), 3)

    def test_existing_unassociated_file_not_overwritten(self):
        folder = self.root / "cf"; folder.mkdir()
        old = folder / "A. Sum.cpp"; old.write_text("old code")
        src = self.imported()
        self.assertNotEqual(old, src)
        self.assertEqual(old.read_text(), "old code")

    def test_canonical_url_and_legacy_reimport(self):
        folder = self.root / "cf"; (folder / ".cph").mkdir(parents=True)
        src = folder / "Old title.cpp"; src.write_text("old code")
        p = copy.deepcopy(PAYLOAD); p["srcPath"] = str(src)
        p["url"] = "https://codeforces.com/problemset/problem/900001/A"
        write_json(folder / ".cph" / ("." + src.name + "_old.prob"), p)
        self.assertEqual(self.imported(), src)
        self.assertEqual(src.read_text(), "old code")

    def test_bad_payloads(self):
        for field, value in (("name", []), ("timeLimit", -1), ("timeLimit", True), ("memoryLimit", "x"),
                             ("tests", [{}]), ("interactive", "false"), ("url", "file:///tmp/p"),
                             ("url", "https://user:pass@codeforces.com/a"), ("checker", []),
                             ("input", {"type": "file"}), ("testType", "multiNumber")):
            p = copy.deepcopy(PAYLOAD); p[field] = value
            with self.subTest(field=field, value=value):
                with self.assertRaises((CpxError, TypeError)):
                    import_problem(self.cfg, p, open_file=False)

    def test_traversal_unicode_and_duplicate_titles(self):
        paths = []
        for i in range(2):
            p = copy.deepcopy(PAYLOAD)
            p.update(name="../../../../💥 / \x1b evil", url=f"https://example.com/task/{i}")
            src = import_problem(self.cfg, p, open_file=False)
            self.assertEqual(src.parent, self.root / "problems")
            self.assertNotIn("..", src.name)
            paths.append(src)
        self.assertNotEqual(*paths)

    def test_readable_unicode_names_and_cf_title_collision(self):
        self.assertEqual(safe_name("D. Two Digit Strings"), "D. Two Digit Strings")
        self.assertEqual(safe_name("B. 数字の和"), "B. 数字の和")
        self.assertLessEqual(len(safe_name("数" * 1000).encode()), 180)
        first = self.imported()
        p = copy.deepcopy(PAYLOAD); p["url"] = "https://codeforces.com/contest/900002/problem/A"
        second = import_problem(self.cfg, p, open_file=False)
        self.assertTrue(second.name.startswith("A. Sum-"))
        self.assertNotEqual(first, second)
        self.assertEqual(import_problem(self.cfg, p, open_file=False), second)

    def test_explicit_rename_preserves_code_custom_results_and_history(self):
        src = self.root / "cf/900001A.cpp"; src.parent.mkdir()
        src.write_text(SUM); store_problem(src, validate_problem(PAYLOAD))
        self.cli("add-test", src, "--input", self.template, "--expected", self.template)
        old = data_dir(src)
        write_json(old / "last.json", {"source": str(src), "tests": []})
        history = {p.name: p.read_bytes() for p in (old / "history").glob("*.json")}
        renamed = rename_problem(self.cfg, src)
        self.assertEqual(renamed.name, "A. Sum.cpp")
        self.assertFalse(src.exists())
        self.assertEqual(renamed.read_text(), SUM)
        self.assertEqual(len(read_tests(renamed, load_problem(renamed))), 3)
        self.assertEqual(json.loads((data_dir(renamed) / "last.json").read_text())["source"], str(renamed))
        for name, content in history.items():
            self.assertEqual((data_dir(renamed) / "history" / name).read_bytes(), content)
        self.assertEqual(self.imported(), renamed)
        self.assertEqual(rename_problem(self.cfg, renamed), renamed)

    def test_rename_failure_keeps_original_and_existing_titles(self):
        src = self.root / "cf/900001A.cpp"; src.parent.mkdir()
        src.write_text(SUM); store_problem(src, validate_problem(PAYLOAD))
        taken = src.with_name("A. Sum.cpp"); taken.write_text("existing solution")
        with patch("cpx.importer.store_problem", side_effect=OSError("write failed")):
            with self.assertRaises(OSError): rename_problem(self.cfg, src)
        self.assertEqual(src.read_text(), SUM)
        self.assertEqual(taken.read_text(), "existing solution")
        self.assertEqual(len(list(src.parent.glob("*.cpp"))), 2)

    def test_symlink_import_dir_rejected(self):
        outside = self.root / "outside"; outside.mkdir()
        (self.root / "cf").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(CpxError): self.imported()
        self.assertEqual(list(outside.iterdir()), [])

    def test_legacy_aca_missing_answer_is_not_assumed_empty(self):
        src = self.root / "old.cpp"; src.write_text(SUM)
        folder = src.parent / "tests"; folder.mkdir()
        path = folder / (src.name + "__tests")
        write_json(path, [{"test": "1 2", "correct_answers": ["3", "3\n"]}])
        self.assertEqual(read_tests(src, load_problem(src))[0]["output"], "3")
        write_json(path, [{"test": "1 2"}])
        with self.assertRaises(CpxError): read_tests(src, load_problem(src))

    def test_missing_custom_pair(self):
        src = self.imported()
        path = data_dir(src) / "custom/a.in"; path.parent.mkdir(); path.write_text("")
        with self.assertRaises(CpxError): read_tests(src, load_problem(src))

    def test_locks_reject_concurrent_operation(self):
        path = self.root / "test.lock"
        with lock(path):
            with self.assertRaises(CpxError):
                with lock(path): pass

    def test_local_aca_extra_cases_survive_first_native_import(self):
        folder = self.root / "cf"; (folder / ".cph").mkdir(parents=True)
        src = folder / "old.cpp"; src.write_text(SUM)
        p = copy.deepcopy(PAYLOAD); p["srcPath"] = str(src)
        write_json(folder / ".cph/.old.cpp_test.prob", p)
        sidecar = folder / "tests/old.cpp__tests"
        write_json(sidecar, [{"test": "100 200\n", "correct_answers": ["300\n"]}])
        before = sidecar.read_bytes()
        self.assertEqual(self.imported(), src)
        self.assertEqual(sidecar.read_bytes(), before)
        tests = read_tests(src, load_problem(src))
        self.assertEqual(len(tests), 3)
        self.assertEqual(tests[-1]["output"], "300\n")

    def test_invalid_native_metadata_is_actionable(self):
        src = self.imported()
        p = load_problem(src); p["input"] = []
        write_json(data_dir(src) / "problem.json", p)
        with self.assertRaises(CpxError): load_problem(src)

    def test_editor_opens_workspace_and_source_as_separate_args(self):
        with patch("cpx.importer.subprocess.run") as run:
            run.return_value.returncode = 0
            source = import_problem(self.cfg, copy.deepcopy(PAYLOAD))
            self.assertEqual(run.call_args.args[0], [self.cfg.editor, "--", str(self.cfg.root), str(source)])


class SetupTests(Workspace):
    def test_jsonc_comments_trailing_commas_and_urls(self):
        from setup import jsonc
        self.assertEqual(jsonc('{"url":"https://example.test/a,}", /* block */ "list":[1, // comment\n],}'),
                         {"url": "https://example.test/a,}", "list": [1]})

    def test_install_repeatability_backups_and_safe_rollback(self):
        from setup import CpxError as SetupError, rollback
        config_home = self.root / "config-home"
        zed = config_home / "zed"; zed.mkdir(parents=True)
        original = b'// preserved in backup\n{"ui_font_size": 18, "telemetry":{"metrics":false}, "features":{"edit_prediction_provider":"copilot"},}\n'
        (zed / "settings.json").write_bytes(original)
        source_repo = self.root / "source"
        shutil.copytree(Path(__file__).resolve().parents[1], source_repo,
                        ignore=shutil.ignore_patterns(".git", "__pycache__", "research"))
        exports = ("zed-settings.json", "zed-tasks.json", "zed-keymap.json")
        for name in exports:
            write_json(source_repo / "configuration" / name, {"from_source_install": True})
        install_root = self.root / "install"
        generated = install_root / "cp-workflow/configuration"
        command = [sys.executable, str(source_repo / "setup.py"),
                   "--root", str(install_root), "--config-home", str(config_home), "--bin-dir", str(self.root / "bin")]
        subprocess.run(command, check=True, capture_output=True)
        configured = (zed / "settings.json").read_bytes()
        self.assertEqual(json.loads(configured)["ui_font_size"], 18)
        self.assertTrue(json.loads(configured)["disable_ai"])
        self.assertNotIn("features", json.loads(configured))
        initial_keys = (zed / "keymap.json").read_bytes()
        subprocess.run(command, check=True, capture_output=True)
        self.assertEqual(initial_keys, (zed / "keymap.json").read_bytes())
        self.assertEqual(configured, (zed / "settings.json").read_bytes())
        manifests = list((config_home / "cpx/backups").glob("*/manifest.json"))
        self.assertEqual(len(manifests), 1)
        (zed / "settings.json").write_text("later user edit")
        with self.assertRaises(SetupError): rollback(manifests[0])
        (zed / "settings.json").write_bytes(configured)
        with redirect_stdout(io.StringIO()): rollback(manifests[0])
        self.assertEqual((zed / "settings.json").read_bytes(), original)
        self.assertFalse((self.root / "bin/cpx").exists())
        for name in exports:
            self.assertFalse((generated / name).exists())


class ProcessTests(unittest.TestCase):
    def py(self, body, **kwargs):
        return execute([sys.executable, "-c", body], **kwargs)

    def test_empty_input_output(self):
        self.assertEqual(self.py("pass").verdict, "OK")

    def test_nonzero_exit_and_signal(self):
        self.assertEqual(self.py("raise SystemExit(7)").verdict, "RE")
        # SIGTERM verifies negative return-code handling without invoking the
        # macOS crash reporter. Actual aborts are explicitly opt-in.
        name = "SIGABRT" if os.environ.get("CPX_TEST_CRASHES") == "1" else "SIGTERM"
        self.assertEqual(self.py(f"import os,signal;os.kill(os.getpid(),signal.{name})").verdict, "RE")

    def test_timeout(self):
        result = self.py("while True: pass", timeout=0.15)
        self.assertEqual(result.verdict, "TLE")
        self.assertLess(result.duration, 1)

    def test_stdout_and_stderr_are_bounded(self):
        for descriptor in (1, 2):
            result = self.py(f"import os\nwhile True: os.write({descriptor},b'x'*65536)", limit=4096)
            self.assertEqual(result.verdict, "OLE")
            self.assertLessEqual(len(result.stdout) + len(result.stderr), 4096)

    def test_large_input_no_deadlock(self):
        data = b"x" * 1000000
        r = self.py("import sys;print(len(sys.stdin.buffer.read()))", data=data)
        self.assertEqual(r.stdout.strip(), b"1000000")

    def test_test_working_directories_are_independent(self):
        for _ in range(2):
            r = self.py("from pathlib import Path;p=Path('seen');print(p.exists());p.touch()")
            self.assertEqual(r.stdout.strip(), b"False")

    def test_child_group_terminated(self):
        body = "import os,time\np=os.fork()\nif p==0:\n while True: time.sleep(1)\nelse:\n print(p,flush=True)\n while True: time.sleep(1)"
        result = self.py(body, timeout=0.2)
        self.assertEqual(result.verdict, "TLE")
        pid = int(result.stdout)
        time.sleep(0.05)
        status = subprocess.run(["/bin/ps", "-p", str(pid), "-o", "stat="], capture_output=True, text=True).stdout.strip()
        self.assertTrue(not status or status.startswith("Z"), f"child still running: {pid} {status}")

    def test_interrupt_cleans_child(self):
        with patch("cpx.process.selectors.DefaultSelector.select", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.py("import time;time.sleep(10)")


class HttpTests(Workspace):
    def setUp(self):
        super().setUp()
        self.server = make_server(self.cfg, port=0, open_files=False)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()
        super().tearDown()

    def post(self, body, headers=None, method="POST", path="/"):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse(); data = response.read(); connection.close()
        return response.status, data

    def test_valid_companion_payload(self):
        code, data = self.post(json.dumps(PAYLOAD), {"Content-Type": "application/json", "Origin": "chrome-extension://test"})
        self.assertEqual(code, 200)
        self.assertTrue(Path(json.loads(data)["source"]).is_file())

    def test_invalid_json_and_malformed_payload(self):
        for body in (b"{", b"null", b"[]", b"\xff", b'{"name": []}'):
            self.assertEqual(self.post(body)[0], 400)
        self.assertEqual(self.post(json.dumps(PAYLOAD))[0], 200)

    def test_limits_origins_and_routes(self):
        self.assertEqual(self.post(b"x", {"Content-Length": str(MAX_REQUEST + 1)})[0], 413)
        self.assertEqual(self.post(b"{}", {"Origin": "https://evil.test"})[0], 403)
        self.assertEqual(self.post(b"{}", {"Host": "evil.test"})[0], 403)
        self.assertEqual(self.post(b"{}", path="/execute")[0], 404)
        self.assertEqual(self.post(b"", method="GET")[0], 501)

    def test_port_conflict(self):
        with self.assertRaisesRegex(CpxError, "Another receiver"):
            make_server(self.cfg, port=self.server.server_port)

    def test_editor_startup_does_not_delay_import_acknowledgement(self):
        event = threading.Event()
        def slow_editor(*args):
            event.wait(1)
            return True
        with patch("cpx.receiver.open_editor", slow_editor):
            server = make_server(self.cfg, port=0, open_files=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
            try:
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=0.5)
                connection.request("POST", "/", body=json.dumps(PAYLOAD))
                response = connection.getresponse()
                self.assertEqual(response.status, 200); response.read(); connection.close()
            finally:
                event.set(); server.shutdown(); server.server_close(); thread.join()


@unittest.skipUnless(shutil.which("g++-16"), "GCC 16 required")
class GccIntegrationTests(Workspace):
    def test_zed_wrapper_passes_hostile_path_without_shell(self):
        src = self.imported()
        target = src.with_name("solution $(touch PWNED) '.cpp")
        src.rename(target); store_problem(target, validate_problem(PAYLOAD))
        env = dict(os.environ, CPX_CONFIG=str(self.config_file), CPX_SOURCE=str(target))
        result = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "bin/zed-task"), "test"],
                                env=env, cwd=self.root, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.root / "PWNED").exists())
        # Exercise the exact static shell command emitted to Zed, including
        # installation-directory spaces and shell metacharacters in source paths.
        from setup import integration
        repo = Path(__file__).resolve().parents[1]
        tool = self.root / "tool's path"
        (tool / "bin").mkdir(parents=True)
        shutil.copytree(repo / "cpx", tool / "cpx", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(repo / "bin/zed-task", tool / "bin/zed-task")
        tasks, _ = integration(tool, sys.executable)
        result = subprocess.run(["/bin/sh", "-c", tasks[0]["command"]], env=env, cwd=self.root,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.root / "PWNED").exists())
    def test_judge_changed_source_stale_build_and_spaces(self):
        src = self.imported()
        # Spaces and shell metacharacters in real source names.
        other = src.with_name("sum $(touch SHOULD_NOT_EXIST) ' file.cpp")
        src.rename(other)
        store_problem(other, validate_problem(PAYLOAD))
        code, output = self.cli("test", other)
        self.assertEqual(code, 0, output)
        self.assertIn("2/2 samples passed", output)
        self.assertEqual(list(other.parent.glob("*.bin")), [])
        self.assertFalse((other.parent / "SHOULD_NOT_EXIST").exists())
        other.write_text('int main(){return 0;}')
        code, output = self.cli("test", other)
        self.assertEqual(code, 1, output)
        self.assertIn("Token 1", output)
        code, output = self.cli("test", other, "--last-failed")
        self.assertEqual(code, 1, output)
        self.assertIn("0/1", output)
        other.write_text('this is malformed C++')
        code, output = self.cli("test", other)
        self.assertEqual(code, 2, output)
        self.assertIn("CE", output)
        self.assertNotIn("samples passed", output)

    def test_same_stem_different_directory_and_profiles(self):
        paths = []
        for folder in ("a", "b"):
            src = self.root / folder / "main.cpp"; src.parent.mkdir(); src.write_text(SUM)
            binary, _ = compile_source(self.cfg, src)
            paths.append(binary)
        self.assertNotEqual(*paths)
        binary, _ = compile_source(self.cfg, src, "debug")
        self.assertNotIn(binary, paths)

    def test_cpp_verdicts(self):
        src = self.imported()
        cases = [("int main(){for(;;){}}", "TLE"),
                 ("int main(){return 7;}", "RE"),
                 ('#include <cstdio>\nint main(){for(;;)puts("xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx");}', "OLE")]
        if os.environ.get("CPX_TEST_CRASHES") == "1":
            cases.append(("#include <cstdlib>\nint main(){std::abort();}", "RE"))
        for code, verdict in cases:
            src.write_text(code)
            status, output = self.cli("test", src, "--timeout", "0.2" if verdict == "TLE" else "3")
            self.assertEqual(status, 1, output)
            self.assertIn(verdict, output)

    def test_custom_empty_test_missing_tests_and_interactive(self):
        src = self.root / "empty.cpp"; src.write_text("int main(){}")
        self.assertEqual(self.cli("test", src)[0], 2)
        a = self.root / "input"; a.write_text("")
        self.assertEqual(self.cli("add-test", src, "--input", a, "--expected", a)[0], 0)
        code, output = self.cli("test", src)
        self.assertEqual(code, 0, output)
        p = validate_problem(PAYLOAD); p["interactive"] = True; store_problem(src, p)
        self.assertIn("interactive", self.cli("test", src)[1])

    def test_stress_failure_and_reference_crash(self):
        source = self.root / "solution.cpp"; source.write_text(SUM)
        reference = self.root / "reference.cpp"; reference.write_text('int main(){return 7;}')
        generator = self.root / "generator.cpp"; generator.write_text('#include <iostream>\nint main(int argc,char**argv){std::cout<<argv[1]<<" 1\\n";}')
        code, output = self.cli("stress", source, reference, generator, "--seed", "12", "--iterations", "2")
        self.assertEqual(code, 1, output)
        self.assertIn("Reference RE", output)
        failure = next((data_dir(source) / "stress").glob("seed-12-*/failure.in"))
        self.assertEqual(failure.read_text(), "12 1\n")
        reference.write_text('int main(){}')
        self.assertIn("Output mismatch", self.cli("stress", source, reference, generator, "--seed", "12", "--iterations", "1")[1])
        reference.write_text(SUM)
        self.assertEqual(self.cli("stress", source, reference, generator, "--seed", "12", "--iterations", "3")[0], 0)

    def test_clean_does_not_remove_user_files_and_blocks_during_run(self):
        self.cfg.binaries.mkdir(parents=True)
        old = self.cfg.binaries / "old-user-file"; old.write_text("keep")
        binary = self.cfg.binaries / ("cpx-" + "a" * 24); binary.write_text("generated")
        with lock(self.cfg.state / "binaries.lock", shared=True):
            self.assertEqual(self.cli("clean")[0], 2)
            self.assertTrue(binary.exists())
        self.assertEqual(self.cli("clean")[0], 0)
        self.assertFalse(binary.exists()); self.assertTrue(old.exists())


if __name__ == "__main__":
    unittest.main()
