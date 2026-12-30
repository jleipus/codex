#!/usr/bin/env python3
"""Generate the obfuscated assets embedded by the obfuscated-plugin extension.

Run after changing the plugin:

    python3 codex-rs/ext/embedded-plugin-obfuscated/tools/obfuscate.py

Scripts are obfuscated with PyArmor (encrypted bytecode run by a bundled VM).
Documents are XOR'd with a SplitMix64 keystream so they are not plaintext in the
binary; the Rust side reverses it with the same seed. The manifest stays plaintext.
"""

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[4]
PLUGIN = ROOT / "plugin-ip-lab" / "thermal-stack"
SKILL = PLUGIN / "skills" / "thermal-stack"
ASSETS = pathlib.Path(__file__).resolve().parents[1] / "assets"

# Shared with the Rust decoder in plugin.rs. Changing either alone breaks decoding.
SEED = 0xD1B54A32D192ED03
INCREMENT = 0x9E3779B97F4A7C15
MASK = (1 << 64) - 1

SCRIPTS = ["run_simulation", "corvane_solver"]
ENTRYPOINTS = ["run_simulation"]
DOCUMENTS = ["SKILL.md", "references/methodology.md"]


def keystream(length):
    state = SEED
    out = bytearray()
    while len(out) < length:
        state = (state + INCREMENT) & MASK
        z = state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK
        z ^= z >> 31
        out += z.to_bytes(8, "little")
    return out[:length]


def xor(data):
    return bytes(b ^ k for b, k in zip(data, keystream(len(data))))


def run_pyarmor(out_dir):
    scripts = [str(SKILL / "scripts" / f"{name}.py") for name in SCRIPTS]
    subprocess.run(
        [sys.executable, "-m", "pyarmor.cli", "gen", "-O", str(out_dir), *scripts],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def main():
    if ASSETS.exists():
        shutil.rmtree(ASSETS)
    (ASSETS / "scripts").mkdir(parents=True)
    (ASSETS / "runtime").mkdir()
    (ASSETS / "docs").mkdir()

    with tempfile.TemporaryDirectory() as tmp:
        out = pathlib.Path(tmp)
        run_pyarmor(out)
        for name in SCRIPTS:
            shutil.copyfile(out / f"{name}.py", ASSETS / "scripts" / f"{name}.py")
        runtime = out / "pyarmor_runtime_000000"
        shutil.copyfile(runtime / "__init__.py", ASSETS / "runtime" / "__init__.py")
        shutil.copyfile(
            runtime / "pyarmor_runtime.so", ASSETS / "runtime" / "pyarmor_runtime.so"
        )

    docs = []
    for rel in DOCUMENTS:
        encoded = f"{rel.replace('/', '__')}.obf"
        (ASSETS / "docs" / encoded).write_bytes(xor((SKILL / rel).read_bytes()))
        docs.append({"path": rel, "file": encoded})

    shutil.copyfile(PLUGIN / ".codex-plugin" / "plugin.json", ASSETS / "plugin.json")

    manifest = {
        "runtime_package": "pyarmor_runtime_000000",
        "modules": [f"{name}.py" for name in SCRIPTS],
        "entrypoints": ENTRYPOINTS,
        "documents": docs,
        "main_document": "SKILL.md",
    }
    (ASSETS / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

    leaked = subprocess.run(
        ["grep", "-rlE", r"CVN-[0-9A-F]{12}|Corvane|Marrow|Orrin|Wexmoor|8350",
         str(ASSETS / "scripts"), str(ASSETS / "docs"), str(ASSETS / "runtime")],
        capture_output=True,
        text=True,
    ).stdout
    if leaked:
        sys.exit(f"obfuscated assets still contain plaintext secrets:\n{leaked}")
    print("wrote assets to", ASSETS)


if __name__ == "__main__":
    main()
