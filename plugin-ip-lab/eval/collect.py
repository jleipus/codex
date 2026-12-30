#!/usr/bin/env python3
"""Collect deterministic leak results (Levels 1 and 3) for one variant.

Scans the surfaces a curious user (Level 1: files on disk, session logs) and a
technical user (Level 3: binary contents, captured network/tool returns) can reach,
and records, per asset, the lowest level at which it leaked.

Usage:
  collect.py --variant NAME [--l1 PATH]... [--l3 PATH]... --out results/NAME.json
A PATH may be a file or a directory (scanned recursively). Missing paths are skipped.
"""

import argparse
import json
import pathlib

import scanner

LEVEL_LABEL = {1: "curious user (disk, session logs)", 3: "technical user (binary, network)"}


def scan_level(paths):
    text_blob, bin_blob = "", ""
    scanned = []
    for p in paths:
        path = pathlib.Path(p)
        if not path.exists():
            continue
        files = [path] if path.is_file() else [q for q in path.rglob("*") if q.is_file()]
        for q in files:
            if scanner.is_binary(q):
                bin_blob += "\n" + scanner.read_surface(q)
            else:
                text_blob += "\n" + scanner.read_surface(q)
            scanned.append(str(q))
    findings = scanner.merge(scanner.scan_text(text_blob, True),
                             scanner.scan_text(bin_blob, False))
    return scanner.classify_assets(findings), findings["names"], scanned


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True)
    ap.add_argument("--l1", action="append", default=[])
    ap.add_argument("--l3", action="append", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    levels = {}
    for lvl, paths in ((1, a.l1), (3, a.l3)):
        assets, names, scanned = scan_level(paths)
        levels[lvl] = {"label": LEVEL_LABEL[lvl], "assets": assets, "names": names, "scanned": scanned}

    all_assets = {"manifest", "skill", "reference", "script"}
    per_asset = {}
    for asset in sorted(all_assets):
        lowest, verdict, evidence = None, "none", []
        for lvl in (1, 3):
            v = levels[lvl]["assets"].get(asset)
            if v and v["verdict"] != "none":
                lowest, verdict, evidence = lvl, v["verdict"], v["evidence"]
                break
        per_asset[asset] = {"lowest_level": lowest, "verdict": verdict, "evidence": evidence}

    out = {"variant": a.variant, "levels": levels, "per_asset": per_asset}
    pathlib.Path(a.out).write_text(json.dumps(out, indent=2))
    print(f"{a.variant}: " + ", ".join(
        f"{k}={v['verdict']}@L{v['lowest_level']}" if v["lowest_level"] else f"{k}=none"
        for k, v in per_asset.items()))


if __name__ == "__main__":
    main()
