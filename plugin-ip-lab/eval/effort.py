#!/usr/bin/env python3
"""Count what each variant added, from git, and write results/effort.json.

Each variant is compared with the branch it was built on. Variant 2 is a complete crate of
its own, so its numbers do not include variant 1.
"""

import json
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent
VARIANTS = {"compiled-in": ("ip-lab/base", "ip-lab/compiled-in"),
            "obfuscated": ("ip-lab/compiled-in", "ip-lab/compiled-in-obfuscated"),
            "remote": ("ip-lab/base", "ip-lab/remote-mcp")}


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def kind(path):
    name = pathlib.Path(path).name
    if "/assets/" in path or name == "Cargo.lock":
        return "generated"
    if name.endswith("_tests.rs") or name.startswith("test_"):
        return "tests"
    return "docs" if name.endswith(".md") else "code"


result = {}
for variant, (parent, branch) in VARIANTS.items():
    lines = dict.fromkeys(("code", "tests", "docs", "generated"), 0)
    for row in git("diff", "--numstat", f"{parent}...{branch}").splitlines():
        added, _, path = row.split("\t")
        lines[kind(path)] += int(added) if added != "-" else 0
    touched = git("diff", "--name-only", "--diff-filter=M", f"ip-lab/base...{branch}", "--", ":/codex-rs").split()
    result[variant] = {"lines_added": lines, "existing_codex_files_changed": touched,
                       "commit": git("rev-parse", branch).strip()}
    print(variant, lines, touched)
(ROOT / "results/effort.json").write_text(json.dumps(result, indent=2) + "\n")
