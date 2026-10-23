from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
from typing import Iterator


class CpxError(Exception):
    """An actionable user-facing error."""


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:24]


def read_json(path: Path, limit: int = 16 * 1024 * 1024):
    if path.stat().st_size > limit:
        raise CpxError(f"JSON file too large: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeError) as exc:
        raise CpxError(f"Invalid JSON in {path}: {exc}") from exc


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".cpx-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def write_json(path: Path, value) -> None:
    atomic_write(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


@contextlib.contextmanager
def lock(path: Path, *, shared: bool = False) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Lock files persist: unlinking one can split concurrent clients across inodes.
    with path.open("a+") as file:
        try:
            fcntl.flock(file, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise CpxError("Another cpx operation is using this source/workspace. Retry when it finishes.") from exc
        try:
            yield
        finally:
            fcntl.flock(file, fcntl.LOCK_UN)


def positive(value, name: str, maximum: float = 3600) -> float:
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or not 0 < value <= maximum:
        raise CpxError(f"{name} must be positive and at most {maximum}")
    return float(value)


def display(value: str, limit: int = 4000) -> str:
    # Never render browser/program-supplied ANSI/OSC/control sequences in a terminal.
    clean = "".join(c if c in "\n\t" or (c.isprintable() and c != "\x1b") else f"\\x{ord(c):02x}" for c in value[:limit])
    return clean + ("\n… [truncated; full output is in cpx results]" if len(value) > limit else "")
