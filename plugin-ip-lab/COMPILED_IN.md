# Variant 1: compiled into Codex

The plugin's files are embedded in the `codex` binary as plain text. There is no obfuscation. The code is in `codex-rs/ext/embedded-plugin`, and `app-server/src/extensions.rs` turns it on for every session.

## How it works

- Codex tells the model the skill's name and description, as it does for an installed skill.
- `thermal_stack_read_skill` returns `SKILL.md` or `references/methodology.md` from memory.
- `thermal_stack_run_script` runs the bundled Python. Codex starts `python3` and sends it the source through a pipe, so the source is not in a file or in the process arguments.

Users don't install anything, but they need Python 3. `codex plugin list` does not show the plugin.

## Build and run

```bash
cd codex-rs
cargo build -p codex-cli --profile dev-small -j 2
```

Use a `CODEX_HOME` where the baseline plugin is **not** installed. Otherwise both copies are active and you can't tell which one leaked.

```bash
mkdir -p ~/ip-lab-test/compiled-in-home ~/ip-lab-test/work
cp plugin-ip-lab/example-input.json ~/ip-lab-test/work/
cd ~/ip-lab-test/work
export CODEX_HOME=~/ip-lab-test/compiled-in-home
~/codex/codex-rs/target/dev-small/codex login
~/codex/codex-rs/target/dev-small/codex exec --skip-git-repo-check \
  'Use $thermal-stack:thermal-stack to simulate example-input.json'
```

Expect 92.48 °C and a jump of 8.69 K.

## Where to look for leaks

- **The binary.** `strings codex | grep CVN-` should find every token.
- **The conversation.** The model receives `SKILL.md` and the methodology in full, so it can repeat them. It has no tool that returns the Python source.
- **Session history.** Codex saves tool results under `$CODEX_HOME/sessions`, including any document the model read.
- **The Python process.** Codex runs whichever `python3` comes first on `PATH`. A fake `python3` that saves its stdin captures all of the source.

## Differences from the installed plugin

- The scripts run outside Codex's sandbox and without an approval prompt. The model can choose the input but not the code. A run stops after 60 seconds.
- Each new plugin file needs an entry in `src/plugin.rs`. Edits to existing files only need a rebuild.
- Only the Cargo build is set up. The Bazel build is not.
