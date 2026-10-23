from __future__ import annotations

from pathlib import Path
import re
import subprocess
import unicodedata

from .common import CpxError, atomic_write, digest, lock
from .config import Config
from .storage import data_dir, find_existing, load_problem, load_tests, store_problem, validate_problem


def safe_name(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    return re.sub(r"[^A-Za-z0-9_-]+", "_", value).strip("._-")[:70] or "problem"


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
            name = (problem["contestId"] + problem["problemIndex"]) if problem["contestId"] else safe_name(problem["name"]) + "-" + digest(problem["url"])[:10]
            source = folder / (name + ".cpp")
            if source.exists() or source.is_symlink():
                source = folder / (name + "-" + digest(problem["url"])[:10] + ".cpp")
            if source.exists() or source.is_symlink():
                raise CpxError(f"Unassociated solution already exists: {source}; refusing to overwrite")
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
