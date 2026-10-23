# Verification record

## Run-card line visibility

Removed the five-line run-card preview limit after it hid two lines of the
2242D sample input. Ordinary cases now appear in full in the result cards;
very large fields retain a 200-row/12000-character display bound. Judging and
stored input/output are unchanged. The nine presentation/browser checks passed
in 2.271 seconds, including a regression covering all 12 input/expected/actual
lines in both stacked and side-by-side layouts, plus bounded huge output.
The installed renderer was also checked against the real current 2242D sample:
all seven input lines appeared without a preview marker.

## Problem-title filenames and highlighting

The updated suite passed **52 tests in 23.388 seconds**; see
[title-tests.txt](title-tests.txt). New coverage verifies readable Unicode names,
duplicate Codeforces titles, preserved code/custom tests/results/history during
an explicit native rename, and rollback when metadata writing fails.

The existing `1133D.cpp` and `2242D.cpp` imports were migrated to problem-title
filenames. Both base titles already existed, so URL-derived suffixes prevented
overwriting those earlier solutions. The source SHA-256 remained
`3c6dccde51b16a1ceaaba9818a86ee3709579605ad0e3d973ed40f06be562551`
for both, with five tests retained for 1133D and one for 2242D. The backup and
rename manifest are under
`~/.config/cpx/backups/title-migration-20261023-170337/`. Original metadata/history
also remains at the old hash for recovery. Active associations and the saved
report source field use the new paths. Earlier solutions were not overwritten.

Zed visibly loaded the new syntax/semantic palette. Its C++ language server was
restarted through the command palette. A real LSP handshake with the installed
Apple clangd 21 returned **32 semantic tokens** covering macros, namespaces,
classes, fields, parameters, methods, functions, template parameters, enums, and
readonly constants. The probe also included `bits/stdc++.h` using the existing
GCC query driver and project compile flags, with no error diagnostics. Full
decoded tokens are in [semantic-token-probe.json](semantic-token-probe.json).

Companion was restarted as a visible Zed task with the updated importer. A live
HTTP reimport of the current 2242D metadata returned 200 and its renamed source,
preserving source bytes and its sample. Ctrl+Option+V in that renamed source
opened its retained case and saved WA report in the right-side browser. No configuration/schema errors appeared
in Zed's log during the update. Settings backup:
`~/.config/cpx/backups/20261023-170325-018324/`.

## Right-side test UI follow-up

The terminal is now docked on the right with a 440-point initial width and the
existing Nerd Font at size 13. Interactive judging uses Catppuccin test cards
showing input, expected output, actual output, verdict, and time for passing and
failing cases. Ctrl+Option+V launches a separate case browser, including before
the first run. Its keyboard-driven curses loop blocks while idle, caches layouts,
and bounds previews; it holds no judge lock. Full files remain available.

The updated full suite passed **49 tests in 24.481 seconds**, including eight
new presentation/browser tests. See [right-panel-tests.txt](right-panel-tests.txt).
These cover narrow/wide Unicode layouts, control-sequence escaping, bounded large
previews, passing-case data, pre-run browsing, edited/CRLF data validation,
pretty AC/CE handling, keyboard events, and absence of a long-lived browser lock.
Deliberate crash tests remained disabled.

In the real Zed application, Ctrl+Option+B on the unchanged existing
`D. Zero Quantity Maximization.cpp` produced four green AC cards in the right
dock, with all four case inputs and outputs visible. Ctrl+Option+V opened the
styled browser with all four case verdicts and the selected case's contents.
Navigation/refresh/quit behavior was also exercised by the automated curses
screen test. Manual navigation was interrupted by concurrent user activity;
no manual navigation or return-focus verification is claimed for this follow-up.

## Crash-alert follow-up

The initial full-suite runs intentionally aborted both a Python child and a C++
test program. The corresponding macOS reports were inspected: all five Python
reports and five `cpx-*` reports from this session show `SIGABRT`, with stack
frames matching those deliberate tests. They were not receiver crashes. The
receiver remained alive on loopback port 27122.

Routine tests now exercise SIGTERM and nonzero exits. Actual SIGABRT tests require
`CPX_TEST_CRASHES=1`, with an explicit warning in the README. No system crash-report
preferences were changed. Reopening these disposable test programs is unnecessary.

Development and verification were performed on the user's Apple Silicon Mac,
23 October 2026, with Homebrew GCC 15.2.0_1, Python 3.14.5, system clangd 21,
and Zed 1.25.2. System Python 3.9.6 is also available.

The full automated suite passed **41 tests in 20.988 seconds**. The raw output is
in [acceptance-log.txt](acceptance-log.txt). The final static Zed shell command
and installation/rollback changes additionally passed targeted wrapper and setup
tests. These cover directory spaces/apostrophes and source filenames containing
literal shell substitution syntax. These are actual GCC and loopback integration
tests, not mocked compiler execution.

Covered: AC/WA/CE/RE/TLE/OLE, empty input/output, CRLF/Unicode whitespace, exact
and float comparison, nonfinite numbers, missing/unsupported data, output floods
on either stream, large stdin, per-test directories, child cleanup, Ctrl+C cleanup,
concurrent locks, identical basenames, changed source, stale builds after CE,
safe cleanup, malformed metadata and HTTP/JSON, Host/Origin rejection,
request limits, occupied ports, path traversal/Unicode/title collisions,
preserved source on reimport, legacy formats/custom cases, slow editor startup,
stress mismatch/reference crash/seed retention, and safe repeatable rollback.

The complete package and setup script also passed Python 3.9 syntax compilation;
the checker suite passed under system Python 3.9.6. The full acceptance suite used
Python 3.14.5. No Linux/Windows run is claimed.

## Real application verification

- Opened the existing `D. Zero Quantity Maximization.cpp` in Zed and ran
  **Ctrl+Option+B**. GCC compiled it and **all four existing ACA tests passed**.
  The source was not rewritten. The compiler's existing unused-variable warning
  remains visible; source cleanup was outside this setup's scope.
- Used the actual Arc **Competitive Companion 2.65.0** extension on Codeforces
  problem 1133D. It sent a real request to port 27122. CPX created `1133D.cpp`,
  attached four samples and metadata, and opened it in the real Zed application.
- Confirmed the newly imported source is **byte-identical** to the 752-byte
  template extracted from Sublime (SHA-256
  `3c6dccde51b16a1ceaaba9818a86ee3709579605ad0e3d973ed40f06be562551`).
- Tested the blank template through the shortcut: it compiled and correctly
  produced WA with empty actual output and saved first-token differences.
- Added a legitimate custom test with **Ctrl+Option+A** in Zed's terminal:
  input `1\n1\n0\n`, expected `1\n`. Clicked Companion again. The same source
  and custom test survived, and all four samples remained available.
- Checked Catppuccin Mocha, the discovered font, non-Vim editing, compact bottom
  terminals, task picker entries, clangd startup, and C++ syntax/semantic colors.
  `disable_ai` is globally true; conventional C++ language support remains active.
- Inspected settings/keymap/tasks in Zed. The initial invalid context syntax was
  corrected using documented equality/or expressions. Final configuration loaded;
  the diagnostics view showed only existing/template unused C++ variables, with
  no configuration errors. A legacy AI setting was migrated by Zed; the migration
  banner is gone. The installer also removes that deprecated legacy provider key
  when encountered on a future run.
- System clangd successfully checked the installed exact template with the GCC
  query driver; no missing `bits/stdc++.h` diagnostic. The workspace was trusted
  only after the user's explicit approval, for `comp_code` only.
- Started **CPX: Start Companion** from Zed and confirmed the single receiver is
  listening on **127.0.0.1:27122**, never a public interface. It remains a visible
  foreground task; Ctrl+C stops it. Arc's existing Sublime port 12345 was preserved.

Stress testing, timeout/crash/OLE cleanup, rollback, and shell-metacharacter edge
cases were verified by automated integration tests. No manual GUI stress-run,
interactive checker, remote submission, or rollback of the user's live settings
is claimed. Rollback was exercised in an isolated temporary installation.

`doctor --probe` compiled and ran the exact 752-byte template. GCC address and
undefined sanitizer link probes failed with `library 'asan' not found` and
`library 'ubsan' not found`. Neither sanitizer is enabled in the debug profile.
Debug instead uses symbols, `LOCAL`, warnings, and libstdc++ assertions.

No memory-limit enforcement or MLE claim is made. Local wall time includes startup
and is not a remote Codeforces timing prediction. No performance figures are
inferred from compiler version or editor marketing.

## Small measured performance probes

[benchmark.json](benchmark.json) records measurements from this Mac/Python 3.14.5:
30 `/usr/bin/true` executions through the runner (first 5 discarded) had a warm
median of **4.04 ms**, including process launch, capture, cleanup, and temporary
directory handling. Twelve fresh CLI `--help` launches (first 2 discarded) had
a median of **90.63 ms** after deferring HTTP/stress module imports; before that
small change the measured median was 116.71 ms. These are local probes under
current desktop load, not guarantees or editor startup measurements. The first
run of a freshly compiled binary was often much slower on this Mac; real case
times are reported without subtracting startup overhead.
