# Architecture and scope

`cpx` is a synchronous Python 3.9+ CLI using only the standard library. Compilation,
subprocess supervision, comparison, persistence, and presentation are separate
modules. Zed is an integration client: short tasks call the stable CLI, passing
source paths through environment variables rather than shell interpolation.
The HTTP receiver imports data and opens Zed; it never compiles or runs imports.

## Foundation decision (23 October 2026)

| Approach | Assessment |
|---|---|
| Adopt Eitri | Useful integrated Companion/TUI/watch/linker workflow, with recent activity. Its current `go.mod` requires Go 1.25.11 and a substantial Charm/TUI dependency graph. A persistent TUI and automatic save watcher add behavior this workflow does not need. |
| Fork selected Eitri components | Execution code needs substantial hardening for this specification. A fork would maintain Go and GPL-2.0-derived components for small orchestration functions. |
| Independent engine (chosen) | Python's native HTTP/JSON/process/file APIs cover the narrow requirements. The important correctness code remains small enough to test directly; no framework, linker, or graphical panel is needed. |

Eitri's repository was created in June 2026 and last pushed 11 October 2026 at
inspection. It is young and actively changed; recency alone does not establish
contest reliability. Source review of `core/judge.go` found unbounded output
buffers, parent-only timeout killing, parallel tests sharing one directory,
whitespace trimming rather than token comparison, and a shared `err` variable
assigned inside concurrent test goroutines. These need investigation/hardening
before adoption. Its external compiler command could use GCC 15, but neither its
Apple Silicon runtime nor sanitizer compatibility was independently tested here.
There was no compelling reason to import or fork its code. No Eitri code is used.

Other options: online-judge-tools (`oj`, MIT) has a mature CLI covering downloads,
testing and submission; it adds Python/network/parser dependencies unnecessary
when Companion already parses problems. CPH (GPL-3.0) supplies useful per-file
test editing and failure detail behavior, but its VS Code frontend is unsuitable
for Zed. Existing ACA/CPH test data is reused through independent format adapters.
We retain the useful import/test feedback loop without a custom UI dependency.

Sources: [Eitri](https://github.com/veryshyjelly/eitri),
[runner](https://github.com/veryshyjelly/eitri/blob/main/core/judge.go),
[dependencies](https://github.com/veryshyjelly/eitri/blob/main/go.mod),
[license](https://github.com/veryshyjelly/eitri/blob/main/LICENSE),
[oj](https://github.com/online-judge-tools/oj),
[CPH](https://github.com/agrawal-d/cph).

## Persistence and safety

Browser data is validated before writes. Only fixed import folders and sanitized
identifiers are used. CF URLs are canonicalized so contest/problemset views
identify the same problem; existing CPH source associations are resolved locally,
never taken from incoming payloads. Source creation is exclusive. Reimport
updates metadata atomically, retains immutable prior snapshots, and leaves custom
tests alone. There is no automatic solution overwrite option. A crash after source
creation but before metadata commit can leave an unassociated file: it is kept,
and a subsequent import uses a collision suffix or reports a conflict.

Mutating source operations hold an advisory OS file lock. The read-only case
browser takes no long-lived judge lock, so leaving it open cannot block judging.
A separate shared/exclusive
lock prevents `clean` deleting builds during CLI use. Different files can compile
independently, even with identical basenames. Binaries use a hash of the canonical
source path and profile; compilation targets a unique temporary file and replaces
the completed binary atomically. A failed compile never returns a runnable path.

Each test gets a new temporary working directory and a new process session.
stdin is file-backed, avoiding pipe deadlock on large input. `selectors` drains
stdout/stderr incrementally under a combined byte cap. Monotonic wall time bounds
the whole process, including pipe lifetime. `finally` kills the process group and
waits for the parent on normal exit, exceptions, Ctrl+C, TLE, and OLE. Deliberate
session escape and malicious native programs require a real OS sandbox, outside
this local development tool's guarantees. Memory limits are never fabricated.

The receiver binds IPv4 loopback only, validates Host/Origin, limits each payload
to 8 MiB, times out slow connections, and rejects unsupported I/O/checker formats.
One synchronous import handler avoids shared-state races and unbounded request threads.
A bounded, single-worker queue opens Zed after HTTP acknowledgement so Companion's
500 ms timeout does not depend on cold editor startup. A local
process can import data without authentication, but no endpoint executes arbitrary
commands, source code, or editor arguments from the payload. URLs open only when
the user invokes `cpx open`; imports open local validated source paths.

## Terminal presentation

Interactive judging prints adaptive Catppuccin test cards; redirected output keeps
the existing plain CLI format. Presentation does not change checkers, execution,
or saved report formats. A separate, on-demand standard-library curses browser
shows current test data and matching saved results. It blocks on keyboard input,
caches layouts, and bounds previews rather than polling or rerunning solutions.
Full case files can be opened in Zed. Display text escapes program control
sequences, handles wide characters, and fits narrow terminal widths. Curses is
imported only for the browser, keeping ordinary judging startup lightweight.

## Deliberate deferrals

No auto-testing on save, persistent dashboard, custom Zed extension, compiler
cache, authentication/submission scraping, memory verdicts, or automatic special
judge inference. Stress testing is deterministic and stops on generator/reference
failures as well as candidate errors. A generator accepts its iteration seed as
`argv[1]`; `--seed S --iterations 1` reproduces the saved failure. Profiles and
timeouts can be set independently for all three programs. Shrinking is deferred.
