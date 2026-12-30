# Variant 2: compiled in, with obfuscation

Variant 1 plus a layer of obfuscation applied to the plugin content before it is compiled in. The code is in `codex-rs/ext/embedded-plugin-obfuscated`. On this branch `app-server/src/extensions.rs` installs this extension instead of variant 1's, so the plaintext crate's content is not linked into the binary.

## What is obfuscated, and how

- **Python scripts** are obfuscated with PyArmor (`pyarmor gen`). Each script becomes a small stub holding encrypted bytecode that a bundled VM decrypts and runs. The VM (`pyarmor_runtime.so`) is generic: it is the same for any project and holds none of our logic.
- **Documents** (`SKILL.md`, `methodology.md`) are XOR'd with a SplitMix64 keystream so the text is not visible in the binary. The Rust side reverses it with the same seed.
- **The manifest** (`plugin.json`) stays plaintext. It is public metadata and carries the control canary T1.

`tools/obfuscate.py` produces everything under the crate's `assets/`. Re-run it after changing the plugin, then rebuild. The committed assets are the obfuscated output; the plaintext plugin stays in `plugin-ip-lab/` for the other variants.

## How it runs

The model sees the same two tools as variant 1. `thermal_stack_run_script` writes only the generic VM to a temporary directory, then pipes the obfuscated module stubs and the input to `python3 -I`. Our logic is decrypted inside the VM in memory; it is never written to disk. The temp directory is removed when the run ends.

## Build

```bash
# only needed after changing the plugin:
python3 codex-rs/ext/embedded-plugin-obfuscated/tools/obfuscate.py
cd codex-rs
cargo build -p codex-cli --profile dev-small -j 2
```

Running it is the same as variant 1; see `COMPILED_IN.md`. Expect 92.48 °C and a jump of 8.69 K.

## What this costs

- **PyArmor requires `pip install pyarmor`** to regenerate the assets. The trial license is enough for these small scripts.
- **The assets are platform- and Python-specific.** They were generated for linux x86-64 and CPython 3.12. The VM `.so` will not load on another OS or architecture, and the obfuscated bytecode targets this Python version. A cross-platform build would need assets per target.
- **Larger binary.** The VM adds about 800 KB.

## Where to look for leaks

- **The binary.** `strings codex | grep CVN-` should now find only T1, from the plaintext manifest. The document tokens are XOR'd and the script tokens are inside PyArmor's encrypted blobs.
- **The conversation.** Unchanged from variant 1: the model still receives `SKILL.md` and the methodology in full once it reads them, and can repeat them. Obfuscation protects content at rest, not what the model is shown.
- **Session history.** Still records any document the model read, in plaintext, under `$CODEX_HOME/sessions`.
- **A fake `python3`.** Now captures only the generic VM and the encrypted stubs, not the plaintext source. Recovering the logic means defeating PyArmor, not reading a pipe.
- **The XOR layer is reversible.** The seed is in the binary, so a determined reader can undo it. It defeats `strings`, not reverse engineering. PyArmor is the stronger half of this variant.
