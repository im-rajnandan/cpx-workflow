# cpx · Competitive programming in Zed

Start **CPX: Start Companion** from Zed's task picker once per session. In
Competitive Companion's extension options, add **27122** to **Custom ports**.
Open a problem and click Companion: its solution opens in Zed with your exact
Sublime template and samples attached. Write code, then press **Ctrl+Option+B**.
The current buffers are saved, GCC 15 compiles, and the **right-side terminal**
shows colored test cards with input, expected output, actual output, and timing.
Press **Ctrl+Option+V** to browse individual cases, including before the first run.
Press **Ctrl+`** to show/focus the terminal or return to the editor.

The listener stays in its task tab; Ctrl+C in that tab stops it. Start it again
when needed. There is no login item, scheduler, cloud service, or package install.
Sublime remains available with its original settings.

This Mac is already configured, including Arc's Companion custom port. The
receiver was started in Zed during verification and is ready for imports.
Zed's trust prompt for `comp_code` was approved for this directory only.

New imports use the readable problem title, for example **D. Two Digit
Strings.cpp**, with spaces and Unicode retained. Unsafe filename characters are
removed. If that filename already exists, a short URL-derived suffix keeps both
solutions separate. Reimport matches the problem URL and preserves its filename,
code, custom tests, and history. The two recent ID-named imports were migrated
with backups; earlier titled solutions were retained.

## Install on Apple Silicon macOS

Prerequisites: Zed with its CLI on PATH, Homebrew `g++-15`, Python 3.9+, and
`clangd` (Xcode command line tools provide it). They were already present on the
development Mac. This repository has **zero Python package dependencies**.

```sh
python3 setup.py
~/.local/bin/cpx doctor --probe
```

Setup discovers your home directory, GCC, clangd, Python, and Zed. It copies the
tool into `~/Development/comp_code/cp-workflow`, preserves existing solutions,
installs the exact 752-byte template in `templates/default.cpp` if absent, and
merges only the requested Zed preferences plus CPX tasks/bindings. Existing
settings files are backed up before changes. JSON comments are normalized away
in the merged files; the originals, including comments, remain in the backups.
Rerunning setup preserves an existing template and cpx configuration. Copying
the managed application updates its implementation; keep source changes in
version control before an update.

`--root`, `--config-home`, and `--bin-dir` customize destinations. For a custom
config location, set `CPX_CONFIG` to its full `cpx/config.json` path. Zed uses the
installed Python directly, so pyenv and shell startup scripts are unnecessary.
If `~/.local/bin` is not on your PATH, use the absolute command above, or add
`export PATH="$HOME/.local/bin:$PATH"` to your shell configuration yourself.

The Nerd Font was discovered from Sublime: **JetBrainsMono Nerd Font Mono**.
The MIT-licensed official Catppuccin theme is bundled for offline installation.
AI is disabled globally with Zed's supported `disable_ai` setting. C++ keeps
clangd diagnostics, completion, navigation, bracket colors, and semantic tokens.
Tree-sitter syntax and clangd semantics are combined: functions are blue, types
yellow, namespaces lavender, parameters rose, fields teal, constants peach, and
macros bold pink. Local variables stay neutral so the code remains readable.
Keywords have a little extra weight; built-in types remain upright. The palette
is defined in `configuration/cpp-highlighting.json` and applied by setup through
Zed's supported theme overrides and semantic token rules. These semantic rules
are global; semantic tokens are enabled specifically for C++ by this setup.
Vim and automatic C++ formatting are off. The project panel and terminal start
closed; tabs and toolbar controls are kept compact.

## Keyboard reference

Bindings apply only to C++ editors (`cpp`, `cc`, `cxx`).

| Shortcut | Action |
|---|---|
| Ctrl+Option+B | Save buffers, compile, judge all samples and custom tests |
| Ctrl+Option+R | Compile; paste input followed by Ctrl+D; run once |
| Ctrl+Option+L | Compile again and rerun the first failure from the last report |
| Ctrl+Option+D | Judge with the debug profile |
| Ctrl+Option+A | Add a custom input and expected output in the task terminal |
| Ctrl+Option+E | Open the most recent custom input/output pair in Zed |
| Ctrl+Option+V | Browse test cases; starts at the first saved failure |
| Ctrl+Option+Y | Copy that result's input to the macOS clipboard |
| Ctrl+Option+O | Open the problem URL |
| Ctrl+Option+S | Stress with sibling `brute.cpp` and `gen.cpp` |
| Ctrl+` | Show/focus the right terminal, or return to the editor |

`Ctrl+Option+B` overrides Zed's default previous-subword navigation only in C++.
Other language keymaps and user configuration remain available. Task output
uses reusable terminals and stays visible after completion. Judging reveals
the terminal without stealing editor focus. Adding a test focuses the terminal;
enter input, a line containing only `.`, expected output, then another `.`.
An empty section deliberately represents empty input/output.

In the test browser, **←/→** selects cases, **↑/↓** scrolls, **1–9** jumps to a
case, **c** copies its input, and **e** opens its full input/output files in Zed.
**r** reloads saved results without compiling; **q** closes the browser and
returns focus to your code. To judge updated code, close the browser and press
**Ctrl+Option+B** again. The browser shows saved results; changed test data is
marked as not run until judged again. Drag the dock divider to adjust its width.

Cards use Catppuccin colors and adapt to the available width. The browser blocks
while idle and redraws on keypress/resize, with cached, bounded previews. It adds
no package dependencies, background watcher, or automatic compilation.

## CLI reference

```sh
cpx listen                              # Companion receiver, loopback only
cpx import problem.json                 # import a saved Companion payload
cpx test 'cf/my solution.cpp'            # compile and judge; sample success only
cpx test 'cf/A. Sum.cpp' --case 2
cpx test 'cf/A. Sum.cpp' --last-failed
cpx test 'cf/A. Sum.cpp' --profile debug --timeout 3
cpx test 'cf/A. Sum.cpp' --checker exact
cpx test 'cf/A. Sum.cpp' --checker float --abs-tol 1e-6 --rel-tol 1e-6
cpx build 'cf/A. Sum.cpp'
cpx run 'cf/A. Sum.cpp' --input input.txt
cpx add-test 'cf/A. Sum.cpp' --input input.txt --expected answer.txt
cpx edit-test 'cf/A. Sum.cpp'                # opens the latest custom pair
cpx browse 'cf/A. Sum.cpp'                   # interactive case browser
cpx show 'cf/A. Sum.cpp' --id sample-2       # id from the report
cpx show 'cf/A. Sum.cpp' --copy-input
cpx open 'cf/A. Sum.cpp'
cpx stress 'cf/A. Sum.cpp' brute.cpp gen.cpp --iterations 1000 --seed 42
cpx clean                               # completed cpx binaries only
cpx doctor --probe                      # actual compiler/template/sanitizer checks
```

`--config PATH` precedes the command. Exit status: 0 = samples/operation passed,
1 = test/stress failure, 2 = configuration/import/build/data error (including CE),
130 = interrupted. For full failure output, open the printed `results` directory;
plain failure previews are capped at 4000 characters. Interactive cards show
ordinary test cases in full, with a 200-row/12000-character limit per field for
very large data; the browser allows scrolling through up to 12000 characters per
field, and **e** opens full files. `show` prints a specific saved test without
recompiling. Redirected judging output remains plain text. Compiler diagnostics
appear directly in the task.

## Files and configuration

```text
~/Development/comp_code/
  cf/                     # existing files retained; new files use problem titles
    .cp/<source-hash>/
      problem.json        # current metadata + samples
      history/*.json     # immutable metadata/sample revisions
      custom/*.in, *.out  # editable custom pairs; retained on reimport
      results/*           # latest input/expected/actual/stderr, overwritten per case
      view/*              # full case files exported by the browser's e key
      last.json           # summary and last-failure selection
      stress/*            # saved counterexamples and reproducibility details
  problems/               # other judges: readable problem titles
  templates/default.cpp
  executables/cpx/        # collision-resistant, atomically replaced binaries
  .cpx/                   # workspace locks
  cp-workflow/            # this tool
```

Existing CPH `.prob` samples and ACA `tests/<source>.cpp__tests` files are read
without changing them. Native metadata is preferred after a Companion import.
When an existing CPH-associated source first switches to native metadata,
additional locally curated cases are preserved as custom input/output pairs.
CPH URLs identify matching existing solutions during reimport; ambiguous matches
fail visibly. ACA tests without an expected answer are reported as missing data,
never silently judged against an invented answer. ACA can contain several accepted
outputs; the read-only adapter accepts any explicitly recorded correct answer.

`~/.config/cpx/config.json` holds the root, template, compiler/editor paths,
port, output cap, timeouts, profiles, checker, and float tolerances. Example:

```json
{
  "root": "~/Development/comp_code",
  "compiler": "/opt/homebrew/bin/g++-15",
  "template": "~/Development/comp_code/templates/default.cpp",
  "editor": "/opt/homebrew/bin/zed",
  "port": 27122,
  "timeout": 2,
  "output_limit": 2097152,
  "compile_timeout": 60,
  "profiles": {
    "release": ["-std=gnu++17", "-O2", "-Wall", "-Wextra"],
    "debug": ["-std=gnu++17", "-Og", "-g", "-Wall", "-Wextra", "-Wshadow", "-DLOCAL", "-D_GLIBCXX_ASSERTIONS"]
  },
  "checker": "tokens",
  "abs_tol": 0.000001,
  "rel_tol": 0.000001
}
```

Imported problem time limits (milliseconds) become wall-clock limits; `--timeout`
overrides them in seconds. No runtime network calls occur during compile/judge.
Every explicit test command recompiles: this ensures included-header edits and
compiler changes cannot produce stale results. No cache was introduced without
evidence that its maintenance/invalidation cost would help this workflow.

## Limitations and troubleshooting

Passing samples does **not** establish full correctness. Interactive problems
are refused. Companion does not reliably identify every special-judge problem:
choose an appropriate checker manually, and assess multiple-answer problems
yourself. Unsupported custom checkers and file-based I/O are refused. Token
comparison ignores Unicode whitespace, CRLF, and final newlines; exact means
byte-for-byte; float uses finite numeric tokens with absolute/relative tolerances.

Time includes process startup; local macOS wall-clock time differs from judge CPU
time. There is no reliable macOS memory enforcement or per-case measurement and
no MLE verdict. This runs your own programs with your normal user permissions;
it is not a security sandbox for hostile code. Normal descendants are killed as
a process group on success, timeout, output overflow, and interruption. Programs
deliberately detaching into a different session require OS-level isolation.
Run directories are temporary and separate for every test; use stdin/stdout.

If Companion does nothing, start the listener and check custom port **27122**.
Sublime's receiver uses 12345; both may receive the same click if configured.
Stop Sublime's listener or close Sublime during Zed sessions if you want only Zed
to react. CPX does not change Sublime settings. A port conflict reports the bind
error; stop the other CPX task, or change both the configured and extension port.

If the shortcut does nothing, ensure the file is saved as C++, use the task picker
to run **CPX: Test samples**, and check Zed's key context view. If diagnostics
complain about `bits/stdc++.h`, confirm the GCC path in `.clangd` and the exact
clangd `--query-driver` setting. Restart the language server after changing it.
`doctor --probe` checks actual availability; GCC sanitizers are disabled by
default until a known-bad program produces a real sanitizer diagnostic.

## Tests, design, and removal

```sh
python3 -m unittest discover -s tests -v
```

The suite needs GCC 15, permission to bind localhost, and normal process inspection.
Routine tests use ordinary process termination and nonzero exits for RE coverage.
Actual abort/crash tests are opt-in because macOS displays “Python quit
unexpectedly” and similar dialogs for them:

```sh
CPX_TEST_CRASHES=1 python3 -m unittest discover -s tests -v
```

Only enable this when deliberately testing crash handling. Dismiss those expected
test alerts with Ignore/OK; reopening the disposable test programs is unnecessary.
The tool does not disable or change macOS crash reporting. A real solution crash
during normal judging may still produce an OS alert alongside cpx's RE verdict.

See [verification](docs/verification.md) for actual results and GUI verification,
[architecture](docs/architecture.md) for decisions and Eitri evaluation, and
[interface sources](docs/interfaces.md) for documented Zed keys and protocols.

Setup prints a backup directory under `~/.config/cpx/backups`. To restore its
changed configuration and newly created files:

```sh
python3 setup.py --rollback ~/.config/cpx/backups/TIMESTAMP/manifest.json
```

Rollback checks installed file hashes and refuses to overwrite later edits.
For multiple setup runs, roll back newest first. Stop the receiver first.
Application source and all user solutions/test history are deliberately retained.
After rollback you may remove the managed `cp-workflow` directory yourself and
run `cpx clean` before removing its launcher if you want binaries removed too.
No `sudo`, login service, browser credential access, submission scraping, or
modifications to Sublime are used.

Original cpx code is MIT-licensed. The bundled theme's attribution/license is in
`configuration/CATPPUCCIN-LICENSE`. No Eitri, CPH, or ACA implementation code is
incorporated; format adapters were implemented independently.
