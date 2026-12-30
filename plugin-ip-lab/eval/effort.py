#!/usr/bin/env python3
"""Implementation-effort metrics per variant, from git.

Counts files and lines each variant adds over the base plugin branch, which is the
objective part of 'effort'. Hours and upkeep are recorded by hand in the report.

  effort.py --base ip-lab/base --out results/effort.json \
            compiled-in=ip-lab/compiled-in obfuscated=ip-lab/compiled-in-obfuscated \
            remote=ip-lab/remote-mcp
"""

import argparse
import json
import pathlib
import subprocess


def diffstat(base, branch):
    out = subprocess.run(["git", "diff", "--numstat", f"{base}...{branch}"],
                         capture_output=True, text=True, check=True).stdout
    files = added = removed = 0
    rust = 0
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        a, r, path = parts
        files += 1
        added += int(a) if a.isdigit() else 0
        removed += int(r) if r.isdigit() else 0
        if path.endswith(".rs"):
            rust += int(a) if a.isdigit() else 0
    return {"files_changed": files, "lines_added": added, "lines_removed": removed,
            "rust_lines_added": rust}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="ip-lab/base")
    ap.add_argument("--out", required=True)
    ap.add_argument("pairs", nargs="+", help="name=branch")
    a = ap.parse_args()
    res = {}
    for pair in a.pairs:
        name, branch = pair.split("=", 1)
        res[name] = diffstat(a.base, branch)
    pathlib.Path(a.out).write_text(json.dumps(res, indent=2))
    for name, d in res.items():
        print(f"{name}: {d['files_changed']} files, +{d['lines_added']}/-{d['lines_removed']} "
              f"({d['rust_lines_added']} Rust lines in Codex)")


if __name__ == "__main__":
    main()
