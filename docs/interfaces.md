# Interface audit

Research date: 23 October 2026. Installed editor: Zed 1.25.2. The version-tagged
`assets/settings/default.json` and macOS default keymap were inspected in addition
to the live documentation. Every generated appearance key exists in that version's
defaults; C++ overrides use supported language settings. Settings are finally
checked in the running editor as part of GUI verification.

| Configuration | Authoritative interface |
|---|---|
| `disable_ai: true` | [AI quick start](https://zed.dev/docs/ai/quick-start#turn-ai-off); disables Agent Panel, Threads Sidebar, predictions, and Inline Assistant |
| `vim_mode`, `show_edit_predictions`, `theme`, font family/size/features, `cursor_blink`, `colorize_brackets` | [Settings reference](https://zed.dev/docs/reference/all-settings), [installed-version defaults](https://github.com/zed-industries/zed/blob/v1.25.2/assets/settings/default.json) |
| `project_panel.starts_open/auto_reveal_entries`, tab-bar buttons, toolbar controls, title-bar onboarding/sign-in/avatar, right terminal dock/width/font/line-height/flexible/starts_open | Same version defaults and [terminal settings](https://zed.dev/docs/terminal); only these targeted subkeys are merged |
| `languages.C++.tab_size/hard_tabs/format_on_save/semantic_tokens/show_edit_predictions` | [C++](https://zed.dev/docs/languages/cpp), [semantic tokens](https://zed.dev/docs/semantic-tokens), version defaults (`combined` semantic mode) |
| `lsp.clangd.binary.path/arguments` | [C++ binary and arguments](https://zed.dev/docs/languages/cpp#binary); exact compiler allowlist supplied to clangd's query-driver option |
| Tasks: `command`, `args`, `env`, `save`, terminal reuse/concurrency/reveal/hide, shell, summary/command visibility | [Tasks](https://zed.dev/docs/tasks); `save: all` for judging and `current` for other tasks |
| `theme_overrides.Catppuccin Mocha.syntax`, `global_lsp_settings.semantic_token_rules`, C++ `semantic_tokens: combined` | [Themes](https://zed.dev/docs/themes), [semantic tokens](https://zed.dev/docs/semantic-tokens), and installed defaults; [clangd token kinds/modifiers](https://clangd.llvm.org/features.html#semantic-highlighting), additionally verified with a live LSP token request |
| `task::Spawn` with `task_name` and C++ editor context | [Keybindings](https://zed.dev/docs/key-bindings), [task binding example](https://zed.dev/docs/tasks#custom-keybindings-for-tasks) |
| Opening source paths | Installed `zed --help`; absolute paths passed as separate arguments after `--` |
| Theme | [Official Catppuccin Zed repository](https://github.com/catppuccin/zed), MIT attribution bundled; theme JSON in Zed's supported `themes/` directory |

Zed tasks are enough for this workflow. The extension API is unnecessary: a custom
extension would add an update/build surface without improving the import/compile
pipeline. See [extension capabilities](https://zed.dev/docs/extensions/capabilities).

## Competitive Companion

The official [protocol documentation](https://github.com/jmerle/competitive-companion#the-format)
defines a JSON object with name, group, URL, interactive flag, limits, sample
array, input/output type, test type, language metadata, and batch identifiers.
The [CustomHost implementation](https://github.com/jmerle/competitive-companion/blob/master/src/hosts/CustomHost.ts)
sends JSON with `Content-Type: application/json` to `http://localhost:PORT/`.
The [host list](https://github.com/jmerle/competitive-companion/blob/master/src/hosts/hosts.ts)
combines built-in ports with user-defined Custom ports. CPX uses custom port 27122
to avoid the existing Sublime listener on 12345 and CPH's default 27121.

CPX preserves relevant normalized metadata (platform, contest/index, title, URL,
limits, interactive/checker policy, and samples). Companion batch/language hints
are transport hints, not executable instructions. AtCoder/CSES/other HTTP(S)
sources and Codeforces use readable problem-title filenames, with a URL-hash
suffix only for collisions. Codeforces contest/index identifiers remain in
metadata. Non-stdin/stdout and interactive execution are unsupported.

ACA settings and packaged source were inspected locally to confirm its template,
compiler command, port, expected-answer arrays, and sample file paths. CPH's
`srcPath` associations are used only from existing on-disk files, never from an
incoming browser request. No third-party implementation code is redistributed.
