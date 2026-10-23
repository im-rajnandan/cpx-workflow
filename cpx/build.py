from __future__ import annotations

import os
from pathlib import Path
import tempfile

from .common import CpxError, digest, display
from .config import Config
from .process import execute


def compile_source(cfg: Config, source: Path, profile: str = "release") -> tuple[Path, float]:
    if profile not in cfg.profiles:
        raise CpxError(f"Unknown profile {profile!r}; choose {', '.join(cfg.profiles)}")
    cfg.binaries.mkdir(parents=True, exist_ok=True)
    target = cfg.binaries / ("cpx-" + digest(str(source) + profile))
    fd, temp = tempfile.mkstemp(prefix=".cpx-build-", dir=cfg.binaries)
    os.close(fd)
    try:
        result = execute([cfg.compiler, str(source), *cfg.profiles[profile], "-o", temp],
                         timeout=cfg.compile_timeout, limit=cfg.output_limit, cwd=source.parent)
        if result.verdict != "OK":
            raise CpxError(f"CE — compilation {result.verdict} ({result.duration:.2f}s)\n" +
                           display((result.stderr + result.stdout).decode(errors="replace"), 16000))
        if result.stderr:
            print(display(result.stderr.decode(errors="replace"), 16000))
        os.replace(temp, target)
        return target, result.duration
    finally:
        Path(temp).unlink(missing_ok=True)
