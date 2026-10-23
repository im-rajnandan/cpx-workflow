from __future__ import annotations

from pathlib import Path

from .build import compile_source
from .checkers import compare
from .common import CpxError, atomic_write, display, read_json, positive, write_json
from .config import Config
from .process import execute
from .storage import data_dir, load_problem, load_tests
from .presentation import Cards, interactive_output


def test_source(cfg: Config, source: Path, *, profile: str = "release", case: int | None = None,
                last_failed: bool = False, timeout: float | None = None, checker: str | None = None,
                abs_tol: float | None = None, rel_tol: float | None = None) -> int:
    problem = load_problem(source)
    if problem.get("interactive"):
        raise CpxError("Unsupported: interactive problems need an interactor; sample judging is disabled")
    for key, kind in (("input", "stdin"), ("output", "stdout")):
        if problem.get(key, {"type": kind}).get("type") != kind:
            raise CpxError(f"Unsupported {key} format")
    if problem.get("testType", "single") != "single":
        raise CpxError("Unsupported test format")
    tests = load_tests(source, problem)
    if not tests:
        raise CpxError("Missing test data. Click Competitive Companion or use cpx add-test.")
    directory = data_dir(source)
    if last_failed:
        report = directory / "last.json"
        if not report.exists():
            raise CpxError("No previous sample report")
        failed = next((t["id"] for t in read_json(report)["tests"] if t["verdict"] != "AC"), None)
        if failed is None:
            raise CpxError("No failing sample in the last run")
        tests = [t for t in tests if t["id"] == failed]
        if not tests:
            raise CpxError("The last failing sample no longer exists; run all tests")
    elif case is not None:
        if not 1 <= case <= len(tests):
            raise CpxError(f"Sample number must be 1..{len(tests)}")
        tests = [tests[case - 1]]
    policy = checker or problem.get("checker", cfg.checker)
    a = cfg.abs_tol if abs_tol is None else abs_tol
    r = cfg.rel_tol if rel_tol is None else rel_tol
    compare(b"", b"", policy, abs_tol=a, rel_tol=r)  # Validate before compilation.
    seconds = timeout if timeout is not None else problem.get("timeLimit", cfg.timeout * 1000) / 1000
    positive(seconds, "timeout")
    view = Cards() if interactive_output() else None
    diagnostics = []
    if view:
        view.start(problem.get("name", source.stem), len(tests), profile)
    else:
        print(display(problem.get("name", source.stem)))
    try:
        executable, elapsed = compile_source(cfg, source, profile, diagnostics=diagnostics.append if view else None)
    except CpxError as exc:
        if view:
            view.error(str(exc))
            return 2
        raise
    if view:
        view.compilation(elapsed, diagnostics)
    else:
        print(f"Compilation: OK ({elapsed:.2f}s)\n")
    reports = []
    for test in tests:
        result = execute([str(executable)], test["input"].encode(), timeout=seconds, limit=cfg.output_limit)
        verdict, reason = result.verdict, ""
        if verdict == "OK":
            comparisons = [compare(expected.encode(), result.stdout, policy, abs_tol=a, rel_tol=r)
                           for expected in test.get("alternatives", [test["output"]])]
            verdict = "AC" if any(c[0] for c in comparisons) else "WA"
            reason = comparisons[0][1] if verdict == "WA" else ""
        elif verdict == "RE":
            reason = f"Exit status {result.returncode}" if result.returncode >= 0 else f"Terminated by signal {-result.returncode}"
        elif verdict == "TLE":
            reason = f"Exceeded wall-clock limit {seconds:g}s"
        elif verdict == "OLE":
            reason = f"Exceeded combined stdout/stderr limit {cfg.output_limit} bytes"
        prefix = directory / "results" / test["id"]
        for suffix, content in (("in", test["input"].encode()), ("expected", test["output"].encode()),
                                ("actual", result.stdout), ("stderr", result.stderr)):
            atomic_write(prefix.with_suffix("." + suffix), content)
        reports.append({"id": test["id"], "verdict": verdict, "seconds": result.duration, "reason": reason,
                        "returncode": result.returncode})
        if view:
            view.test(test, reports[-1], result.stdout.decode(errors="replace"), result.stderr.decode(errors="replace"))
        else:
            print(f"{test['id']:<15} {verdict:<4} {result.duration * 1000:.1f} ms")
        if not view and result.stderr and verdict == "AC":
            print("stderr: " + display(result.stderr.decode(errors="replace")))
    write_json(directory / "last.json", {"source": str(source), "checker": policy, "tests": reports})
    passed = sum(t["verdict"] == "AC" for t in reports)
    if view:
        view.finish(passed, len(reports))
    else:
        print(f"\n{passed}/{len(reports)} samples passed")
    if passed != len(reports):
        if not view:
            show_result(source, next(t["id"] for t in reports if t["verdict"] != "AC"))
        return 1
    return 0


def show_result(source: Path, case_id: str | None = None, *, copy_input: bool = False):
    directory = data_dir(source)
    report = directory / "last.json"
    if not report.exists():
        raise CpxError("No saved test report; run cpx test first")
    tests = read_json(report)["tests"]
    selected = next((t for t in tests if t["id"] == case_id), None) if case_id else next((t for t in tests if t["verdict"] != "AC"), tests[0])
    if selected is None or not selected["id"].startswith(("sample-", "custom-")) or "/" in selected["id"] or ".." in selected["id"]:
        raise CpxError("Unknown/invalid test id")
    prefix = directory / "results" / selected["id"]
    if copy_input:
        import subprocess
        subprocess.run(["/usr/bin/pbcopy"], input=prefix.with_suffix(".in").read_bytes(), check=True, timeout=5)
        print("Test input copied")
        return
    print(f"\n{selected['id']} — {selected['verdict']}")
    if selected["reason"]:
        print(display(selected["reason"]))
    for suffix, label in (("in", "Input"), ("expected", "Expected"), ("actual", "Actual"), ("stderr", "stderr")):
        data = prefix.with_suffix("." + suffix).read_bytes()
        if suffix != "stderr" or data:
            print(f"\n{label}:\n{display(data.decode(errors='replace'))}")
    print(f"\nFull data: {prefix.parent}")
