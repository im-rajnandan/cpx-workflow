"""Bounded POSIX subprocess execution, including process-group cleanup."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import selectors
import signal
import subprocess
import tempfile
import time

from .common import positive


@dataclass
class Result:
    verdict: str
    stdout: bytes
    stderr: bytes
    duration: float
    returncode: int


def execute(argv: list[str], data: bytes = b"", *, timeout: float = 2,
            limit: int = 2 * 1024 * 1024, cwd: Path | None = None) -> Result:
    positive(timeout, "timeout")
    if limit < 1:
        raise ValueError("output limit must be positive")
    with tempfile.TemporaryFile() as stdin, tempfile.TemporaryDirectory(prefix="cpx-run-") as work:
        stdin.write(data)
        stdin.seek(0)
        start = time.monotonic()
        process = subprocess.Popen(argv, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   cwd=cwd or work, start_new_session=True)
        streams = [bytearray(), bytearray()]
        verdict = "OK"
        total = 0
        selector = selectors.DefaultSelector()
        try:
            for i, pipe in enumerate((process.stdout, process.stderr)):
                os.set_blocking(pipe.fileno(), False)
                selector.register(pipe, selectors.EVENT_READ, i)
            while selector.get_map() or process.poll() is None:
                remaining = timeout - (time.monotonic() - start)
                if remaining <= 0:
                    verdict = "TLE"
                    break
                if not selector.get_map():
                    try:
                        process.wait(timeout=remaining)
                    except subprocess.TimeoutExpired:
                        verdict = "TLE"
                    break
                for key, _ in selector.select(remaining):
                    chunk = os.read(key.fileobj.fileno(), 65536)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    room = max(0, limit - total)
                    streams[key.data].extend(chunk[:room])
                    total += len(chunk)
                    if total > limit:
                        verdict = "OLE"
                        break
                if verdict != "OK":
                    break
            duration = time.monotonic() - start
        finally:
            # Also kill descendants if the parent exits successfully while a child lives.
            # A program deliberately escaping its session is outside this local runner's scope.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            selector.close()
            process.stdout.close()
            process.stderr.close()
        if verdict == "OK" and process.returncode:
            verdict = "RE"
        return Result(verdict, bytes(streams[0]), bytes(streams[1]), duration, process.returncode)
