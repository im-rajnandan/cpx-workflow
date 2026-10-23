from __future__ import annotations

import os
from pathlib import Path
import shutil

from .common import CpxError, positive, read_json

DEFAULT_FLAGS = ["-std=gnu++17", "-O2", "-Wall", "-Wextra"]


class Config:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path or os.environ.get("CPX_CONFIG", Path.home() / ".config/cpx/config.json")).expanduser()
        data = read_json(self.path) if self.path.exists() else {}
        if not isinstance(data, dict):
            raise CpxError("Configuration must be a JSON object")
        allowed = {"root", "compiler", "template", "editor", "port", "timeout", "output_limit", "compile_timeout", "profiles", "checker", "abs_tol", "rel_tol"}
        if set(data) - allowed:
            raise CpxError(f"Unknown configuration keys: {sorted(set(data) - allowed)}")
        self.root = Path(data.get("root", Path.home() / "Development/comp_code")).expanduser().resolve()
        self.compiler = str(data.get("compiler", shutil.which("g++-15") or "g++-15"))
        self.template = Path(data.get("template", self.root / "templates/default.cpp")).expanduser()
        self.editor = str(data.get("editor", shutil.which("zed") or "zed"))
        self.port = data.get("port", 27122)
        if type(self.port) is not int or not 1024 <= self.port <= 65535:
            raise CpxError("port must be an integer from 1024 to 65535")
        self.timeout = positive(data.get("timeout", 2), "timeout")
        self.compile_timeout = positive(data.get("compile_timeout", 60), "compile_timeout")
        self.output_limit = data.get("output_limit", 2 * 1024 * 1024)
        if type(self.output_limit) is not int or not 1024 <= self.output_limit <= 64 * 1024 * 1024:
            raise CpxError("output_limit must be 1024..67108864 bytes")
        self.profiles = data.get("profiles", {"release": DEFAULT_FLAGS, "debug": ["-std=gnu++17", "-Og", "-g", "-Wall", "-Wextra", "-Wshadow", "-DLOCAL", "-D_GLIBCXX_ASSERTIONS"]})
        if not isinstance(self.profiles, dict) or not self.profiles or any(not isinstance(v, list) or not all(isinstance(s, str) for s in v) for v in self.profiles.values()):
            raise CpxError("profiles must map profile names to lists of compiler arguments")
        self.checker = data.get("checker", "tokens")
        self.abs_tol = data.get("abs_tol", 1e-6)
        self.rel_tol = data.get("rel_tol", 1e-6)
        self.binaries = self.root / "executables/cpx"
        self.state = self.root / ".cpx"

    def source(self, value: str | Path) -> Path:
        path = Path(value).expanduser().resolve()
        if not path.is_file() or path.suffix.lower() not in {".cpp", ".cc", ".cxx"}:
            raise CpxError(f"Not a C++ source file: {path}")
        return path
