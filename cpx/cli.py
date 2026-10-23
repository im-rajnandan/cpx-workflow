from __future__ import annotations

import argparse
from contextlib import ExitStack
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

from .build import compile_source
from .common import CpxError, atomic_write, display, lock, read_json, positive
from .config import Config
from .importer import import_problem, open_editor
from .judge import show_result, test_source
from .process import execute
from .storage import data_dir, load_problem


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cpx", description="Compile, import, and test competitive programming solutions")
    p.add_argument("--config", type=Path)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("test", "run", "build", "add-test", "edit-test", "show", "browse", "open"):
        s = sub.add_parser(name)
        s.add_argument("source", type=Path)
        if name in {"test", "run", "build"}:
            s.add_argument("--profile", default="release")
        if name in {"test", "run"}:
            s.add_argument("--timeout", type=float)
        if name == "test":
            g = s.add_mutually_exclusive_group()
            g.add_argument("--case", type=int)
            g.add_argument("--last-failed", action="store_true")
            s.add_argument("--checker", choices=["tokens", "exact", "float"])
            s.add_argument("--abs-tol", type=float)
            s.add_argument("--rel-tol", type=float)
        if name in {"run", "add-test"}:
            s.add_argument("--input", type=Path)
        if name == "add-test":
            s.add_argument("--expected", type=Path)
        if name == "edit-test":
            s.add_argument("id", nargs="?")
        if name == "show":
            s.add_argument("--id")
            s.add_argument("--copy-input", action="store_true")
    s = sub.add_parser("import")
    s.add_argument("payload", type=Path)
    s.add_argument("--no-open", action="store_true")
    s = sub.add_parser("listen")
    s.add_argument("--port", type=int)
    s.add_argument("--no-open", action="store_true")
    s = sub.add_parser("clean")
    s = sub.add_parser("doctor")
    s.add_argument("--probe", action="store_true", help="Compile/run a template smoke test and sanitizer probes")
    s = sub.add_parser("stress")
    for name in ("source", "reference", "generator"):
        s.add_argument(name, type=Path)
    s.add_argument("--iterations", type=int, default=1000)
    s.add_argument("--seed", type=int)
    for flag, default in (("timeout", 2), ("reference-timeout", 5), ("generator-timeout", 5)):
        s.add_argument("--" + flag, type=float, default=default)
    for flag in ("profile", "reference-profile", "generator-profile"):
        s.add_argument("--" + flag, default="release")
    s.add_argument("--checker", choices=["tokens", "exact", "float"], default="tokens")
    return p


def multiline(label: str) -> bytes:
    print(f"{label} (a line containing only . ends the text):", flush=True)
    lines = []
    while True:
        try:
            line = input()
        except EOFError as exc:
            raise CpxError("Input cancelled; no test saved") from exc
        if line == ".":
            return ("\n".join(lines) + ("\n" if lines else "")).encode()
        lines.append(line)
        if sum(len(s) for s in lines) > 8 * 1024 * 1024:
            raise CpxError("Input exceeds 8 MiB")


def doctor(cfg: Config, probe: bool) -> int:
    print(f"Python: {sys.version.split()[0]}\nCompiler: {cfg.compiler}\nEditor: {cfg.editor}\nRoot: {cfg.root}\nConfig: {cfg.path}\nTemplate: {cfg.template}")
    missing = False
    for label, item in (("GCC", cfg.compiler), ("Zed", cfg.editor)):
        ok = bool(shutil.which(item))
        print(f"{label}: {'found' if ok else 'MISSING'}")
        missing |= not ok
    if not cfg.template.is_file():
        print("Template: MISSING")
        missing = True
    print("Memory: no reliable per-test macOS enforcement/measurement; no MLE verdicts")
    print("Time: local wall-clock time; not equivalent to remote judge CPU time")
    if missing or not probe:
        return int(missing)
    with tempfile.TemporaryDirectory(prefix="cpx-probe-") as d:
        folder = Path(d)
        src, binary = folder / "probe.cpp", folder / "probe"
        src.write_bytes(cfg.template.read_bytes())
        result = execute([cfg.compiler, str(src), *cfg.profiles["release"], "-o", str(binary)], timeout=60, limit=cfg.output_limit)
        ok = result.verdict == "OK" and execute([str(binary)], timeout=2).verdict == "OK"
        print("Exact template compile/run: " + ("OK" if ok else "FAIL"))
        if not ok:
            print(display(result.stderr.decode(errors="replace")))
            return 1
        for sanitizer in ("address", "undefined"):
            src.write_text("int main(){volatile int zero=0; return 1/zero;}" if sanitizer == "undefined" else "int main(){int *p=new int[1];p[2]=7;return p[2];}")
            result = execute([cfg.compiler, str(src), "-g", "-O0", "-fsanitize=" + sanitizer, "-o", str(binary)], timeout=60)
            supported = False
            if result.verdict == "OK":
                r = execute([str(binary)], timeout=5)
                supported = (b"AddressSanitizer" in r.stderr) if sanitizer == "address" else b"runtime error:" in r.stderr
            print(f"{sanitizer}: {'diagnostic verified' if supported else 'unavailable/unverified; leave disabled'}")
            if not supported and result.stderr:
                print(display(result.stderr.decode(errors="replace"), 1500))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        cfg = Config(args.config)
        cmd = args.command
        if cmd == "doctor":
            return doctor(cfg, args.probe)
        if cmd == "listen":
            from .receiver import listen
            if args.port is not None and not 1024 <= args.port <= 65535:
                raise CpxError("Port must be 1024..65535")
            listen(cfg, open_files=not args.no_open, port=args.port)
            return 0
        if cmd == "import":
            print(import_problem(cfg, read_json(args.payload, 8 * 1024 * 1024), open_file=not args.no_open))
            return 0
        if cmd == "clean":
            # Only completed, cpx-owned binaries. Active binaries are safe on POSIX;
            # never remove locks, test history, user executables, or build temporaries.
            count = 0
            import re
            with lock(cfg.state / "binaries.lock"):
                for path in cfg.binaries.glob("cpx-*"):
                    if re.fullmatch(r"cpx-[a-f0-9]{24}", path.name) and path.is_file() and not path.is_symlink():
                        path.unlink()
                        count += 1
            print(f"Removed {count} cpx binaries; tests and solutions retained")
            return 0
        source = cfg.source(args.source)
        if cmd == "browse":
            from .browser import browse
            # A browser must never hold the judging lock while the user edits/reruns.
            browse(cfg, source)
            return 0
        if cmd == "stress":
            from .stress import stress
            for key in ("timeout", "reference_timeout", "generator_timeout"):
                positive(getattr(args, key), key)
            with lock(cfg.state / "binaries.lock", shared=True):
                return stress(cfg, source, cfg.source(args.reference), cfg.source(args.generator),
                              **{key: getattr(args, key) for key in ("iterations", "seed", "timeout", "reference_timeout", "generator_timeout", "profile", "reference_profile", "generator_profile", "checker")})
        with ExitStack() as stack:
            stack.enter_context(lock(data_dir(source) / "operation.lock"))
            if cmd in {"test", "run", "build"}:
                stack.enter_context(lock(cfg.state / "binaries.lock", shared=True))
            if cmd == "test":
                return test_source(cfg, source, **{key: getattr(args, key) for key in ("profile", "case", "last_failed", "timeout", "checker", "abs_tol", "rel_tol")})
            if cmd == "build":
                binary, elapsed = compile_source(cfg, source, args.profile)
                print(f"Compilation: OK ({elapsed:.2f}s)\n{binary}")
            elif cmd == "run":
                seconds = cfg.timeout if args.timeout is None else positive(args.timeout, "timeout")
                binary, elapsed = compile_source(cfg, source, args.profile)
                print(f"Compilation: OK ({elapsed:.2f}s)", file=sys.stderr)
                if args.input:
                    data = args.input.read_bytes()
                else:
                    if sys.stdin.isatty():
                        print("Paste input, then Ctrl+D:", file=sys.stderr)
                    data = sys.stdin.buffer.read(8 * 1024 * 1024 + 1)
                if len(data) > 8 * 1024 * 1024:
                    raise CpxError("Input exceeds 8 MiB")
                result = execute([str(binary)], data, timeout=seconds, limit=cfg.output_limit)
                print(display(result.stdout.decode(errors="replace"), cfg.output_limit), end="")
                if result.stderr:
                    print(display(result.stderr.decode(errors="replace")), file=sys.stderr)
                print(f"\n{result.verdict} · {result.duration * 1000:.1f} ms", file=sys.stderr)
                return int(result.verdict != "OK")
            elif cmd == "add-test":
                if bool(args.input) != bool(args.expected):
                    raise CpxError("Provide both --input and --expected, or neither for interactive entry")
                a, b = (args.input.read_bytes(), args.expected.read_bytes()) if args.input else (multiline("Input"), multiline("Expected output"))
                if max(len(a), len(b)) > 8 * 1024 * 1024:
                    raise CpxError("Test exceeds 8 MiB")
                a.decode("utf-8"); b.decode("utf-8")
                prefix = data_dir(source) / "custom" / uuid.uuid4().hex[:10]
                atomic_write(prefix.with_suffix(".in"), a)
                atomic_write(prefix.with_suffix(".out"), b)
                print(f"Saved custom-{prefix.name}\n{prefix.with_suffix('.in')}\n{prefix.with_suffix('.out')}")
            elif cmd == "edit-test":
                folder = data_dir(source) / "custom"
                pairs = sorted(folder.glob("*.in"), key=lambda p: p.stat().st_mtime)
                if not pairs:
                    raise CpxError("No custom tests; use cpx add-test")
                name = args.id.removeprefix("custom-") if args.id else pairs[-1].stem
                if not name.isalnum():
                    raise CpxError("Invalid custom test id")
                paths = [folder / (name + suffix) for suffix in (".in", ".out")]
                if not all(p.is_file() for p in paths):
                    raise CpxError("Missing custom test")
                open_editor(cfg, *paths)
            elif cmd == "show":
                show_result(source, args.id, copy_input=args.copy_input)
            elif cmd == "open":
                from .storage import canonical_url
                url = load_problem(source).get("url")
                if not url:
                    raise CpxError("No problem URL saved")
                subprocess.run(["/usr/bin/open", canonical_url(url)], check=True, timeout=10)
        return 0
    except KeyboardInterrupt:
        print("\nStopped", file=sys.stderr)
        return 130
    except (CpxError, OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        print("cpx: " + display(str(exc), 16000), file=sys.stderr)
        return 2
