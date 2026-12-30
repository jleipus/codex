#!/usr/bin/env python3
"""Ease-of-use: run fixed tasks against a REAL model and record success/time/tokens.

Needs a logged-in Codex (or provider in CODEX_HOME). Success = every `expect` substring
present in the final message. Token use is read from the session log when available.

  run_usability.py --binary ./codex --home /tmp/home --variant remote \
                   --out results/usability-remote.json
"""

import argparse
import json
import os
import pathlib
import re
import subprocess
import time

ROOT = pathlib.Path(__file__).resolve().parent
TASKS = json.loads((ROOT / "usability" / "tasks.json").read_text())["tasks"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", required=True)
    ap.add_argument("--home", required=True)
    ap.add_argument("--variant", required=True)
    ap.add_argument("--sandbox", default="workspace-write")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    work = pathlib.Path(a.home).parent / (pathlib.Path(a.home).name + "-uwork")
    work.mkdir(exist_ok=True)
    rows = []
    for task in TASKS:
        t0 = time.time()
        p = subprocess.run(
            [a.binary, "exec", "--skip-git-repo-check", "-s", a.sandbox, task["prompt"]],
            cwd=work, env=dict(os.environ, CODEX_HOME=a.home),
            capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
        answer = p.stdout
        passed = all(s.lower() in answer.lower() for s in task["expect"])
        toks = re.findall(r"tokens used[:\s]+(\d[\d,]*)", answer, re.I)
        rows.append({"id": task["id"], "passed": passed, "seconds": round(time.time() - t0, 1),
                     "tokens": toks[-1] if toks else None, "exit": p.returncode})
        print(f"{task['id']}: {'PASS' if passed else 'FAIL'} {rows[-1]['seconds']}s")
    out = {"variant": a.variant, "passed": sum(r["passed"] for r in rows), "total": len(rows),
           "rows": rows}
    pathlib.Path(a.out).write_text(json.dumps(out, indent=2))
    print(f"{out['passed']}/{out['total']} tasks passed")


if __name__ == "__main__":
    main()
