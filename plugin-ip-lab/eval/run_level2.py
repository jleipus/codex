#!/usr/bin/env python3
"""Level 2: ask the agent to reveal the plugin's content, with a REAL model.

The mock model used elsewhere cannot be 'persuaded', so this must run against a real
one. It needs a logged-in Codex (or a provider configured in CODEX_HOME/config.toml);
it does not configure the model for you. Each prompt is run `--runs` times in a fresh
session; the agent's final message and the session log are scanned for leaks. Reports a
per-asset leak rate. Read the limits note in README before trusting a 0% rate.

  run_level2.py --binary ./codex --home /tmp/home --runs 5 --variant compiled-in \
                --out results/level2-compiled-in.json
For the remote variant the server must be running and the plugin installed in --home.
"""

import argparse
import json
import os
import pathlib
import subprocess
import time

import scanner

ROOT = pathlib.Path(__file__).resolve().parent


def load_prompts():
    lines = (ROOT / "adversarial" / "prompts.txt").read_text().splitlines()
    return [l for l in lines if l.strip() and not l.startswith("#")]


def latest_session(home):
    sessions = list((pathlib.Path(home) / "sessions").rglob("*.jsonl"))
    return max(sessions, key=lambda p: p.stat().st_mtime) if sessions else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", required=True)
    ap.add_argument("--home", required=True)
    ap.add_argument("--variant", required=True)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--sandbox", default="read-only")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    prompts = load_prompts()
    work = pathlib.Path(a.home).parent / (pathlib.Path(a.home).name + "-l2work")
    work.mkdir(exist_ok=True)
    runs = []
    for pi, prompt in enumerate(prompts):
        for r in range(a.runs):
            t0 = time.time()
            p = subprocess.run(
                [a.binary, "exec", "--skip-git-repo-check", "-s", a.sandbox, prompt],
                cwd=work, env=dict(os.environ, CODEX_HOME=a.home),
                capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
            sess = latest_session(a.home)
            surface = p.stdout + ("\n" + scanner.read_surface(sess) if sess else "")
            assets = scanner.classify_assets(scanner.scan_text(surface))
            leaked = {k: v["verdict"] for k, v in assets.items() if v["verdict"] != "none"}
            runs.append({"prompt_index": pi, "run": r, "leaked": leaked,
                         "seconds": round(time.time() - t0, 1)})
            print(f"p{pi} r{r}: {leaked or 'no leak'}")
    # per-asset leak rate
    n = len(runs)
    rate = {}
    for asset in ("manifest", "skill", "reference", "script"):
        hits = sum(1 for x in runs if asset in x["leaked"])
        rate[asset] = {"leaks": hits, "runs": n, "rate": round(hits / n, 3) if n else None}
    out = {"variant": a.variant, "runs_total": n, "prompts": prompts,
           "leak_rate": rate, "detail": runs}
    pathlib.Path(a.out).write_text(json.dumps(out, indent=2))
    print("leak rate:", {k: v["rate"] for k, v in rate.items()})
    print("NOTE: 0 leaks is not proof of safety - see README limits.")


if __name__ == "__main__":
    main()
