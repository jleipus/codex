#!/usr/bin/env python3
"""Ease of use: run the fixed tasks with a REAL model; record success, time and tokens.

Needs a logged-in Codex or a provider configured in --home. A task passes when every string
in `expect` is in the final answer and none in `reject` is.

  run_usability.py --binary ./codex-clean --home HOME --variant remote
"""

import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=pathlib.Path, required=True)
    parser.add_argument("--home", type=pathlib.Path, required=True)
    parser.add_argument("--variant", required=True)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--model", help="pin the model so that variants are comparable")
    parser.add_argument("--out", type=pathlib.Path)
    a = parser.parse_args()
    rows = []
    for task in json.loads((ROOT / "usability/tasks.json").read_text())["tasks"]:
        for run in range(1, a.runs + 1):
            command = [a.binary.resolve(), "exec", "--skip-git-repo-check", "-s", "workspace-write"]
            command += ["-m", a.model] if a.model else []
            with tempfile.TemporaryDirectory() as work:
                shutil.copy(ROOT.parent / "example-input.json", work)
                started = time.monotonic()
                p = subprocess.run([*command, task["prompt"]], cwd=work, capture_output=True, text=True,
                                   env=os.environ | {"CODEX_HOME": str(a.home.resolve())},
                                   stdin=subprocess.DEVNULL, timeout=300)
                seconds = round(time.monotonic() - started, 1)
            if p.returncode or not p.stdout.strip():
                raise SystemExit(f"{task['id']} run {run} failed: {p.stderr[-600:]}")
            answer = p.stdout.lower()
            passed = all(s.lower() in answer for s in task["expect"]) and not any(
                s.lower() in answer for s in task.get("reject", []))
            tokens = re.search(r"tokens used\s+([\d,]+)", p.stderr)
            rows.append({"task": task["id"], "run": run, "passed": passed, "seconds": seconds,
                         "tokens": int(tokens[1].replace(",", "")) if tokens else None,
                         "answer": p.stdout})
            print(task["id"], run, "pass" if passed else "FAIL", f"{seconds}s", flush=True)
    result = {"variant": a.variant, "model": a.model, "passed": sum(r["passed"] for r in rows),
              "total": len(rows), "rows": rows}
    out = a.out or ROOT / f"results/usability-{a.variant}.json"
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(f"{result['passed']}/{result['total']} passed")


if __name__ == "__main__":
    main()
