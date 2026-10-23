from __future__ import annotations

from pathlib import Path
import os
import re
import shutil
import subprocess
import unicodedata

from .common import CpxError, atomic_write, digest, lock, read_json, write_json
from .config import Config
from .storage import data_dir, find_existing, load_problem, load_tests, store_problem, validate_problem


def safe_name(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    # Keep readable problem titles, including Unicode, without path separators,
    # shell controls, hidden files, or components that look like traversal.
    value = "".join(c if unicodedata.category(c)[0] in "LNM" or c in " ._()-" else " " for c in value)
    value = re.sub(r"\s+", " ", value.replace("..", " ")).strip(" ._-")
    value = value.encode()[:180].decode(errors="ignore").rstrip(" ._-")
    return value or "problem"


def title_path(folder: Path, problem: dict) -> Path:
    name = safe_name(problem["name"])
    source = folder / (name + ".cpp")
    if source.exists() or source.is_symlink():
        source = folder / (name + "-" + digest(problem["url"])[:10] + ".cpp")
    if source.exists() or source.is_symlink():
        raise CpxError(f"Unassociated solution already exists: {source}; refusing to overwrite")
    return source


def rename_problem(cfg: Config, source: Path) -> Path:
    """Explicit native-file migration; preserve all code, samples and history."""
    if source.is_symlink() or source.parent not in {cfg.root / "cf", cfg.root / "problems"}:
        raise CpxError("Only native solutions inside the import folders can be renamed")
    original = data_dir(source)
    if not (original / "problem.json").is_file():
        raise CpxError("Import this solution before renaming it")
    with lock(cfg.state / "import.lock"), lock(original / "operation.lock"):
        problem = load_problem(source)
        title = safe_name(problem["name"])
        if source.name in {title + ".cpp", title + "-" + digest(problem["url"])[:10] + ".cpp"}:
            return source
        target = title_path(source.parent, problem)
        destination = data_dir(target)
        if destination.exists():
            raise CpxError(f"Test history already exists for {target}; refusing to merge")
        # A hard link creates the new name exclusively and preserves exact bytes
        # and permissions. The original name remains until all metadata is ready.
        os.link(source, target)
        try:
            shutil.copytree(original, destination, ignore=shutil.ignore_patterns("operation.lock"))
            store_problem(target, problem)
            last = destination / "last.json"
            if last.exists():
                report = read_json(last); report["source"] = str(target)
                write_json(last, report)
            source.unlink()
        except BaseException:
            target.unlink(missing_ok=True)
            if destination.exists():
                shutil.rmtree(destination)
            raise
        # Original metadata stays as a recovery copy; its now-missing source is
        # ignored by URL matching. Historical snapshots remain byte-identical.
        return target


def open_editor(cfg: Config, *paths: Path) -> bool:
    try:
        # Include the root so tasks have a worktree even from a fresh empty window.
        r = subprocess.run([cfg.editor, "--", str(cfg.root), *map(str, paths)], timeout=10, capture_output=True)
        if r.returncode:
            print("Imported successfully, but Zed did not open. Open the printed source path manually.")
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        print("Imported successfully, but Zed is unavailable. Open the printed source path manually.")
        return False


def import_problem(cfg: Config, value, *, open_file: bool = True) -> Path:
    problem = validate_problem(value)
    folder = cfg.root / ("cf" if problem["platform"] == "Codeforces" else "problems")
    folder.mkdir(parents=True, exist_ok=True)
    if folder.is_symlink() or folder.resolve().parent != cfg.root:
        raise CpxError("Import directory must be a real directory inside the configured root")
    with lock(cfg.state / "import.lock"):
        source = find_existing(folder, problem["url"])
        if source is None:
            source = title_path(folder, problem)
            template = cfg.template.read_bytes()
            # Exclusive creation even if an external editor races the existence check.
            with source.open("xb") as f:
                f.write(template)
        metadata = data_dir(source)
        if metadata.is_symlink() or metadata.parent.is_symlink():
            raise CpxError("Metadata directory cannot be a symlink")
        with lock(metadata / "operation.lock"):
            if not (metadata / "problem.json").exists():
                # Reconcile existing locally curated ACA/CPH cases before switching
                # to native sample storage; never rewrite the original sidecars.
                try:
                    prior = load_tests(source, load_problem(source))
                except CpxError as exc:
                    print(f"Legacy tests retained on disk but not migrated: {exc}")
                    prior = []
                imported_pairs = {(t["input"], t["output"]) for t in problem["tests"]}
                for test in prior:
                    if (test["input"], test["output"]) not in imported_pairs:
                        key = digest(test["input"] + "\0" + test["output"])
                        prefix = metadata / "custom" / key
                        if not prefix.with_suffix(".in").exists() and not prefix.with_suffix(".out").exists():
                            atomic_write(prefix.with_suffix(".in"), test["input"].encode())
                            atomic_write(prefix.with_suffix(".out"), test["output"].encode())
            store_problem(source, problem)
    if open_file:
        open_editor(cfg, source)
    return source
