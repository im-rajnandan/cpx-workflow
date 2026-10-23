"""Persistent sample snapshots, editable custom pairs, and read-only legacy adapters."""
from __future__ import annotations

import json
from pathlib import Path
import re
import time
from urllib.parse import urlsplit, urlunsplit

from .common import CpxError, digest, read_json, write_json


def data_dir(source: Path) -> Path:
    source = source.resolve()
    return source.parent / ".cp" / digest(str(source))


def canonical_url(value: str) -> str:
    if not isinstance(value, str) or len(value) > 4096 or any(ord(c) < 33 for c in value):
        raise CpxError("Problem URL must be a valid HTTP(S) URL")
    try:
        u = urlsplit(value)
        if u.scheme not in {"http", "https"} or not u.hostname or u.username or u.password or u.port not in {None, 80, 443}:
            raise ValueError()
    except ValueError as exc:
        raise CpxError("Problem URL must be a valid HTTP(S) URL without credentials or a custom port") from exc
    host = u.hostname.lower()
    if host in {"www.codeforces.com", "m1.codeforces.com", "m2.codeforces.com", "codeforces.com"}:
        m = re.fullmatch(r"/(?:problemset/problem/(\d+)/([A-Za-z][A-Za-z0-9]*)|contest/(\d+)/problem/([A-Za-z][A-Za-z0-9]*))/?", u.path)
        if m:
            contest, index = m.group(1) or m.group(3), (m.group(2) or m.group(4)).upper()
            return f"https://codeforces.com/problemset/problem/{contest}/{index}"
    return urlunsplit(("https", host, u.path.rstrip("/"), u.query, ""))


def validate_tests(value) -> list[dict]:
    if not isinstance(value, list) or len(value) > 500:
        raise CpxError("Invalid test data: expected a list of at most 500 tests")
    result = []
    for test in value:
        if not isinstance(test, dict) or not all(isinstance(test.get(k), str) for k in ("input", "output")):
            raise CpxError("Invalid test data: every test needs string input and output (empty strings are allowed)")
        if any(len(test[k].encode()) > 8 * 1024 * 1024 for k in ("input", "output")):
            raise CpxError("A test exceeds the 8 MiB input/output limit")
        result.append({"input": test["input"], "output": test["output"]})
    return result


def validate_problem(value) -> dict:
    if not isinstance(value, dict):
        raise CpxError("Problem payload must be a JSON object")
    p = {}
    for field in ("name", "group"):
        text = value.get(field, "")
        if not isinstance(text, str) or len(text) > 1000 or (field == "name" and not text.strip()):
            raise CpxError(f"Invalid problem {field}")
        p[field] = text
    p["url"] = canonical_url(value.get("url"))
    if type(value.get("interactive", False)) is not bool:
        raise CpxError("interactive must be a boolean")
    p["interactive"] = value.get("interactive", False)
    for field, default in (("timeLimit", 2000), ("memoryLimit", 256)):
        number = value.get(field, default)
        if type(number) is not int or not 0 < number <= 10**9:
            raise CpxError(f"Invalid {field}")
        p[field] = number
    p["tests"] = validate_tests(value.get("tests"))
    for field, expected in (("input", "stdin"), ("output", "stdout")):
        item = value.get(field, {"type": expected})
        if not isinstance(item, dict) or item.get("type") != expected:
            raise CpxError(f"Unsupported {field} format: only {expected} is supported")
        p[field] = {"type": expected}
    if value.get("testType", "single") != "single":
        raise CpxError("Unsupported test format (testType must be single)")
    p["testType"] = "single"
    checker = value.get("checker", "tokens")
    if not isinstance(checker, str) or checker not in {"tokens", "exact", "float"}:
        raise CpxError("Unsupported custom checker; configure a suitable checker externally")
    p["checker"] = checker
    m = re.fullmatch(r"https://codeforces.com/problemset/problem/(\d+)/([A-Z][A-Z0-9]*)", p["url"])
    p["platform"] = "Codeforces" if m else urlsplit(p["url"]).hostname
    p["contestId"] = m.group(1) if m else None
    p["problemIndex"] = m.group(2) if m else None
    return p


def legacy_problem(source: Path) -> dict | None:
    matches = []
    legacy = source.parent / ".cph"
    if legacy.is_dir():
        for path in sorted(legacy.glob("*.prob")):
            # CPH's filename prefix is only a filter; srcPath is checked below.
            if not path.name.startswith("." + source.name + "_"):
                continue
            p = read_json(path)
            if isinstance(p, dict) and isinstance(p.get("srcPath"), str) and Path(p["srcPath"]).resolve() == source:
                matches.append(p)
    if len(matches) > 1:
        urls = {p.get("url") for p in matches}
        if len(urls) != 1:
            raise CpxError("Ambiguous CPH metadata; import this problem explicitly")
    return matches[-1] if matches else None


def load_problem(source: Path) -> dict:
    target = data_dir(source) / "problem.json"
    if target.exists():
        p = read_json(target)
        if not isinstance(p, dict) or p.get("source") != str(source):
            raise CpxError("Invalid problem metadata/source association")
        validate_problem(p)
        return p
    return legacy_problem(source) or {"name": source.stem, "tests": []}


def load_tests(source: Path, problem: dict) -> list[dict]:
    tests = []
    # Prefer ACA's currently edited test set over historical CPH samples when unimported.
    aca = [source.parent / "tests" / (source.name + "__tests"), source.with_name(source.name + "__tests"),
           source.parent / "tests" / (source.name + ".json")]
    has_native = (data_dir(source) / "problem.json").exists()
    legacy_paths = [p for p in aca if p.exists()] if not has_native else []
    if legacy_paths:
        seen = set()
        for path in legacy_paths:
            data = read_json(path)
            if not isinstance(data, list):
                raise CpxError(f"Unsupported ACA test format: {path}")
            for item in data:
                if not isinstance(item, dict) or not isinstance(item.get("test"), str):
                    raise CpxError(f"Invalid ACA test data: {path}")
                answers = item.get("correct_answers", [])
                if not answers and isinstance(item.get("expected_output"), str):
                    answers = [item["expected_output"]]
                if not isinstance(answers, list) or not answers or not all(isinstance(a, str) for a in answers):
                    raise CpxError(f"Missing expected output in {path}; add an expected answer first")
                key = (item["test"], tuple(answers))
                if key not in seen:
                    seen.add(key)
                    tests.append({"input": item["test"], "output": answers[0], "alternatives": answers})
    else:
        tests = validate_tests(problem.get("tests", []))
    for i, t in enumerate(tests):
        t["id"] = f"sample-{i + 1}"
    custom = data_dir(source) / "custom"
    if custom.exists():
        stems = {p.stem for p in custom.iterdir() if p.suffix in {".in", ".out"}}
        for stem in sorted(stems):
            a, b = custom / (stem + ".in"), custom / (stem + ".out")
            if not a.is_file() or not b.is_file():
                raise CpxError(f"Missing custom test pair: {a}, {b}")
            if a.stat().st_size > 8 * 1024 * 1024 or b.stat().st_size > 8 * 1024 * 1024:
                raise CpxError("Custom test exceeds 8 MiB")
            tests.append({"id": "custom-" + stem, "input": a.read_text(), "output": b.read_text()})
    return tests


def find_existing(folder: Path, url: str) -> Path | None:
    found = set()
    for path in (folder / ".cp").glob("*/problem.json"):
        p = read_json(path)
        if p.get("url") == url:
            source = Path(p["source"])
            if source.parent == folder and not source.is_symlink() and source.is_file():
                found.add(source)
    for path in (folder / ".cph").glob("*.prob"):
        try:
            p = read_json(path)
            if not isinstance(p, dict) or not isinstance(p.get("url"), str):
                continue
            if canonical_url(p["url"]) != url or not isinstance(p.get("srcPath"), str):
                continue
            source = Path(p["srcPath"])
            if source.parent.resolve() == folder and not source.is_symlink() and source.is_file() and source.suffix in {".cpp", ".cc", ".cxx"}:
                found.add(source.resolve())
        except (CpxError, OSError, ValueError):
            continue
    if len(found) > 1:
        raise CpxError("Several existing solutions match this URL; keep them intact and select one explicitly")
    return next(iter(found), None)


def store_problem(source: Path, problem: dict) -> None:
    source = source.resolve()
    folder = data_dir(source)
    value = dict(problem, source=str(source), schema=1)
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    # Content-addressed snapshots retain prior samples and metadata across reimports.
    revision = folder / "history" / (digest(text) + ".json")
    if not revision.exists():
        write_json(revision, value)
    write_json(folder / "problem.json", value)
