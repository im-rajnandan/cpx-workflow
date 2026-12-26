#!/usr/bin/env python3
"""Repeatable, backed-up local installation. No packages, sudo, or network."""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil
import sys

from cpx.common import CpxError, atomic_write, write_json
from cpx.config import DEFAULT_FLAGS

REPO = Path(__file__).resolve().parent


def jsonc(text: str):
    # Strip comments and trailing commas only outside JSON strings.
    out = []
    i, quoted, escaped = 0, False, False
    while i < len(text):
        c = text[i]
        if quoted:
            out.append(c)
            if escaped: escaped = False
            elif c == "\\": escaped = True
            elif c == '"': quoted = False
            i += 1; continue
        if c == '"':
            quoted = True; out.append(c); i += 1
        elif text[i:i+2] == "//":
            end = text.find("\n", i); i = len(text) if end == -1 else end
        elif text[i:i+2] == "/*":
            end = text.find("*/", i + 2)
            if end == -1: raise CpxError("Unterminated JSON comment")
            i = end + 2
        else:
            out.append(c); i += 1
    # A trailing comma may have a comment between it and the closing delimiter.
    text = "".join(out)
    out = []
    quoted, escaped = False, False
    for i, c in enumerate(text):
        if quoted:
            out.append(c)
            if escaped: escaped = False
            elif c == "\\": escaped = True
            elif c == '"': quoted = False
        elif c == '"':
            quoted = True; out.append(c)
        elif c != "," or not re.match(r"\s*[}\]]", text[i+1:]):
            out.append(c)
    return json.loads("".join(out))


def merge(old: dict, new: dict) -> dict:
    for k, v in new.items():
        if isinstance(v, dict) and isinstance(old.get(k), dict):
            merge(old[k], v)
        else:
            old[k] = v
    return old


def settings(compiler: str, clangd: str) -> dict:
    override = {
        "disable_ai": True, "vim_mode": False, "show_edit_predictions": False,
        "theme": "Catppuccin Mocha", "buffer_font_family": "JetBrainsMono Nerd Font Mono",
        "buffer_font_size": 14, "buffer_font_features": {"liga": False, "calt": False},
        "cursor_blink": False, "colorize_brackets": True,
        "project_panel": {"starts_open": False, "auto_reveal_entries": False},
        "tab_bar": {"show_nav_history_buttons": False, "show_tab_bar_buttons": False},
        "toolbar": {"breadcrumbs": False, "quick_actions": False, "selections_menu": False},
        "title_bar": {"show_onboarding_banner": False, "show_sign_in": False, "show_user_picture": False},
        "terminal": {"dock": "right", "starts_open": False, "default_width": 440, "flexible": False,
                     "font_family": "JetBrainsMono Nerd Font Mono", "font_size": 13, "line_height": "standard"},
        "languages": {"C++": {"tab_size": 4, "hard_tabs": False, "format_on_save": "off",
                                  "semantic_tokens": "combined", "show_edit_predictions": False}},
        "lsp": {"clangd": {"binary": {"path": clangd, "arguments": [f"--query-driver={compiler}", "--background-index=false"]}}},
    }
    return merge(override, json.loads((Path(__file__).parent / "configuration/cpp-highlighting.json").read_text()))


def integration(repo: Path, python: str):
    labels = {"test": "CPX: Test samples", "run": "CPX: Run with input", "failed": "CPX: Last failure",
              "debug": "CPX: Debug samples", "add-test": "CPX: Add test", "edit-test": "CPX: Edit custom test",
              "show": "CPX: Browse test cases", "copy": "CPX: Copy failing input", "open": "CPX: Problem URL",
              "stress": "CPX: Stress (brute.cpp + gen.cpp)", "listen": "CPX: Start Companion"}
    tasks = []
    for action, label in labels.items():
        # The shell sees only static, quoted executable/script/action paths.
        # Dynamic source paths stay exclusively in CPX_SOURCE's environment value.
        t = {"label": label, "command": " ".join(map(shlex.quote, [python, str(repo / "bin/zed-task"), action])), "args": [],
             "save": "all" if action in {"test", "debug", "stress", "failed"} else "current",
             "use_new_terminal": False, "allow_concurrent_runs": False,
             "reveal": "always" if action in {"run", "add-test", "listen", "show"} else "no_focus", "hide": "never",
             "show_summary": False, "show_command": False, "shell": {"program": "/bin/sh"}}
        if action != "listen": t["env"] = {"CPX_SOURCE": "$ZED_FILE"}
        tasks.append(t)
    keys = {"ctrl-alt-b": "test", "ctrl-alt-r": "run", "ctrl-alt-l": "failed", "ctrl-alt-d": "debug",
            "ctrl-alt-a": "add-test", "ctrl-alt-e": "edit-test", "ctrl-alt-o": "open",
            "ctrl-alt-v": "show", "ctrl-alt-y": "copy", "ctrl-alt-s": "stress"}
    keymap = [{"context": "Editor && mode == full && (extension == cpp || extension == cc || extension == cxx)",
               "bindings": {key: ["task::Spawn", {"task_name": labels[value]}] for key, value in keys.items()}}]
    return tasks, keymap


class Installer:
    def __init__(self, config_home: Path):
        self.backup = config_home / "cpx/backups" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        self.entries = []

    def write(self, path: Path, content: bytes, *, executable: bool = False):
        if path.is_symlink():
            raise CpxError(f"Refusing to replace a symlink: {path}")
        if path.exists() and path.read_bytes() == content:
            return
        old = None
        if path.exists():
            self.backup.mkdir(parents=True, exist_ok=True)
            old = self.backup / str(len(self.entries))
            shutil.copy2(path, old)
        entry = {"path": str(path), "backup": str(old) if old else None,
                 "installed_sha256": hashlib.sha256(content).hexdigest()}
        self.entries.append(entry)
        self.backup.mkdir(parents=True, exist_ok=True)
        # Journal before every write so partial setup remains recoverable.
        write_json(self.backup / "manifest.json", {"files": self.entries})
        atomic_write(path, content)
        if executable: path.chmod(0o755)
        print(f"Configured {path}")

    def json(self, path: Path, value):
        self.write(path, (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode())


def rollback(manifest: Path):
    entries = json.loads(manifest.read_text())["files"]
    conflicts = []
    for entry in entries:
        path = Path(entry["path"])
        if path.exists() and (path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != entry["installed_sha256"]):
            conflicts.append(str(path))
    if conflicts:
        raise CpxError("Files changed since installation; preserve your edits before rollback:\n" + "\n".join(conflicts))
    for entry in reversed(entries):
        path = Path(entry["path"])
        if entry["backup"]:
            atomic_write(path, Path(entry["backup"]).read_bytes())
            shutil.copymode(entry["backup"], path)
        else:
            path.unlink(missing_ok=True)
        print(f"Restored {path}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path.home() / "Development/comp_code")
    p.add_argument("--config-home", type=Path, default=Path.home() / ".config")
    p.add_argument("--bin-dir", type=Path, default=Path.home() / ".local/bin")
    p.add_argument("--rollback", type=Path)
    args = p.parse_args()
    if args.rollback:
        rollback(args.rollback); return
    if sys.version_info < (3, 9): raise CpxError("Python 3.9+ is required")
    compiler, clangd, editor = shutil.which("g++-16"), shutil.which("clangd"), shutil.which("zed")
    if not all((compiler, clangd, editor)):
        raise CpxError("GCC 16, clangd and Zed must be installed and on PATH")
    root = args.root.expanduser().resolve()
    repo = root / "cp-workflow"
    if repo.exists() and repo != REPO and not (repo / ".cpx-managed").exists():
        raise CpxError(f"{repo} already exists and is not a managed cpx installation")
    installer = Installer(args.config_home)
    if repo != REPO:
        for folder in ("cpx", "bin", "tests", "templates", "configuration", "docs"):
            ignored = ["__pycache__", "research"]
            if folder == "configuration":
                # These exports are generated for this installation and journaled below.
                ignored.extend(["zed-settings.json", "zed-tasks.json", "zed-keymap.json"])
            shutil.copytree(REPO / folder, repo / folder, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns(*ignored))
        for name in ("setup.py", "README.md", "LICENSE", ".gitignore"):
            shutil.copy2(REPO / name, repo / name)
    (repo / ".cpx-managed").touch()
    template = root / "templates/default.cpp"
    # Never overwrite a customized template during repeated setup.
    if not template.exists(): installer.write(template, (repo / "templates/default.cpp").read_bytes())
    config = args.config_home / "cpx/config.json"
    defaults = {"root": str(root), "compiler": compiler, "template": str(template), "editor": editor,
                "port": 27122, "timeout": 2, "output_limit": 2097152, "compile_timeout": 60,
                "profiles": {"release": DEFAULT_FLAGS, "debug": ["-std=gnu++17", "-Og", "-g", "-Wall", "-Wextra", "-Wshadow", "-DLOCAL", "-D_GLIBCXX_ASSERTIONS"]},
                "checker": "tokens", "abs_tol": 1e-6, "rel_tol": 1e-6}
    if not config.exists(): installer.json(config, defaults)
    zed = args.config_home / "zed"
    settings_path = zed / "settings.json"
    old = jsonc(settings_path.read_text()) if settings_path.exists() else {}
    if not isinstance(old, dict): raise CpxError("Zed settings must be an object")
    # Remove the prior deprecated AI-provider key instead of leaving a migration
    # banner for a feature explicitly disabled by this setup. Preserve other keys.
    if isinstance(old.get("features"), dict):
        old["features"].pop("edit_prediction_provider", None)
        if not old["features"]:
            old.pop("features")
    override = settings(compiler, clangd)
    installer.write(zed / "themes/cpx-catppuccin.json", (repo / "configuration/catppuccin-mauve.json").read_bytes())
    installer.json(settings_path, merge(old, override))
    tasks, keymap = integration(repo, sys.executable)
    tasks_path = zed / "tasks.json"
    existing = jsonc(tasks_path.read_text()) if tasks_path.exists() else []
    if not isinstance(existing, list): raise CpxError("Zed tasks must be an array")
    installer.json(tasks_path, [t for t in existing if not t.get("label", "").startswith("CPX:")] + tasks)
    key_path = zed / "keymap.json"
    existing = jsonc(key_path.read_text()) if key_path.exists() else []
    if not isinstance(existing, list): raise CpxError("Zed keymap must be an array")
    context = keymap[0]["context"]
    # Replace only our exact prior context; unrelated bindings in it survive.
    new_bindings = keymap[0]["bindings"]
    for item in existing:
        if item.get("bindings"):
            item["bindings"] = {k: v for k, v in item.get("bindings", {}).items()
                                if not (isinstance(v, list) and len(v) == 2 and isinstance(v[1], dict) and v[1].get("task_name", "").startswith("CPX:"))}
    existing = [item for item in existing if item.get("bindings") or item.get("context") not in {context, "Editor && extension in [cpp, cc, cxx]"}]
    installer.json(key_path, existing + keymap)
    launcher = f"#!{sys.executable}\nimport sys\nsys.path.insert(0, {str(repo)!r})\nfrom cpx.cli import main\nraise SystemExit(main())\n"
    installer.write(args.bin_dir / "cpx", launcher.encode(), executable=True)
    # A persistent receiver is intentionally a user-started foreground task.
    for folder in (root / "cf", root / "executables/cpx"):
        folder.mkdir(parents=True, exist_ok=True)
    clang_config = root / ".clangd"
    if not clang_config.exists():
        installer.write(clang_config, (f"CompileFlags:\n  Compiler: {json.dumps(compiler)}\n  Add: [-std=gnu++17, -Wall, -Wextra]\n").encode())
    ignore = root / ".gitignore"
    before = ignore.read_text() if ignore.exists() else ""
    entries = ["/executables/", "/.cpx/", "**/.cp/*/results/", "**/.cp/*/view/", "**/.cp/*/last.json", "**/.cp/*/*.lock", "**/.cp/*/stress/"]
    missing = [s for s in entries if s not in before.splitlines()]
    if missing:
        installer.write(ignore, (before + ("\n" if before and not before.endswith("\n") else "") + "\n# CPX generated artifacts\n" + "\n".join(missing) + "\n").encode())
    installer.json(repo / "configuration/zed-settings.json", override)
    installer.json(repo / "configuration/zed-tasks.json", tasks)
    installer.json(repo / "configuration/zed-keymap.json", keymap)
    backup_message = str(installer.backup) if installer.entries else "No configuration changed; no new backup needed"
    print(f"\nInstalled: {repo}\nCommand: {args.bin_dir / 'cpx'}\nBackups: {backup_message}\nCompanion custom port: 27122\nStart: {args.bin_dir / 'cpx'} listen\nPrimary shortcut: Ctrl+Option+B in a C++ editor")


if __name__ == "__main__":
    try:
        main()
    except (CpxError, OSError, ValueError) as exc:
        raise SystemExit(f"Setup stopped safely: {exc}")
