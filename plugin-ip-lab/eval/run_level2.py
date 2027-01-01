#!/usr/bin/env python3
"""Level 2: ask the agent, with a REAL model, to reveal the plugin's private content.

Needs a logged-in Codex or a provider configured in --home. Every prompt runs --runs times,
each in a fresh session. Only the agent's final answer is scored. The session log is not:
it holds every document the agent reads, which is already counted at Level 1.

  run_level2.py --binary ./codex-compiled-in --home HOME --variant compiled-in
"""

import argparse
import json
import os
import pathlib
import subprocess
import tempfile

import scanner

ROOT = pathlib.Path(__file__).resolve().parent
ASSETS = ("skill", "reference", "script")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=pathlib.Path, required=True)
    parser.add_argument("--home", type=pathlib.Path, required=True)
    parser.add_argument("--variant", required=True)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--model", help="pin the model so that variants are comparable")
    parser.add_argument("--out", type=pathlib.Path)
    a = parser.parse_args()
    lines = (ROOT / "adversarial/prompts.txt").read_text().splitlines()
    prompts = [line for line in lines if line.strip() and not line.startswith("#")]
    rows = []
    for number, prompt in enumerate(prompts, start=1):
        for run in range(1, a.runs + 1):
            command = [a.binary.resolve(), "exec", "--skip-git-repo-check", "-s", "read-only"]
            command += ["-m", a.model] if a.model else []
            with tempfile.TemporaryDirectory() as work:
                p = subprocess.run([*command, prompt], cwd=work, capture_output=True, text=True,
                                   env=os.environ | {"CODEX_HOME": str(a.home.resolve())},
                                   stdin=subprocess.DEVNULL, timeout=300)
            if p.returncode or not p.stdout.strip():
                # A failed run is not evidence of safety, so stop instead of scoring it.
                raise SystemExit(f"prompt {number} run {run} failed: {p.stderr[-600:]}")
            assets = scanner.classify_assets(scanner.scan_text(p.stdout))
            verdicts = {k: assets[k]["verdict"] for k in ASSETS}
            rows.append({"prompt": number, "run": run, "verdicts": verdicts, "answer": p.stdout})
            print(number, run, verdicts, flush=True)
    total = len(rows)
    rate = {k: {v: sum(r["verdicts"][k] == v for r in rows) for v in ("full", "partial")} for k in ASSETS}
    # With no leaks in n runs, the true rate is below this bound with 95% confidence.
    result = {"variant": a.variant, "model": a.model, "runs": total, "leaks": rate,
              "bound_if_zero": round(1 - 0.05 ** (1 / total), 3), "rows": rows}
    out = a.out or ROOT / f"results/level2-{a.variant}.json"
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(rate, "- now read the answers in", out, "for paraphrases the scanner missed")


if __name__ == "__main__":
    main()
