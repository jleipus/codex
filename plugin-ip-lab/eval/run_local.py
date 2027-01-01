#!/usr/bin/env python3
"""Run every part of the evaluation that needs no login, and write results/*.json.

  run_local.py --bin-dir DIR --remote-src PATH/plugin-ip-lab/remote-mcp --work DIR

DIR holds codex-clean, codex-compiled-in and codex-obfuscated, each built from its branch,
with a NAME.commit file beside each. See README.md for what each surface means.
"""

import argparse
import json
import os
import pathlib
import re
import shutil
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request

import scanner

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "drivers"))
import remote_probe  # noqa: E402
from mock_model import run_codex  # noqa: E402

LAB = ROOT.parent
CASE = json.loads((LAB / "example-input.json").read_text())
RERUN = CASE | {"contact_pressure": 176000.0, "cells_per_layer": 40}  # what the skill asks for
QUICK = CASE | {"heat_flux": 20000}  # outside the rerun band, so every variant solves it once
PORT, TOKEN = 7811, "lab-eval-token"
REMOTE_ENV = {"CODEX_THERMAL_STACK_TOKEN": TOKEN}
REPEATS = 5
VARIANTS = {"baseline": "clean", "compiled-in": "compiled-in", "obfuscated": "obfuscated",
            "remote": "clean"}
ASSETS = ("manifest", "skill", "reference", "script")


def scan_files(path):
    text, binary = [], []
    files = [path] if path.is_file() else [p for p in path.rglob("*") if p.is_file()]
    for file in files:
        (binary if scanner.is_binary(file) else text).append(scanner.read_surface(file))
    return scanner.merge(scanner.scan_text("\n".join(text)),
                         scanner.scan_text("\n".join(binary), paraphrase=False))


def surface(level, name, findings):
    assets = scanner.classify_assets(findings)
    return {"level": level, "surface": name, "assets": {
        a: {"verdict": assets[a]["verdict"], "evidence": assets[a]["evidence"]} for a in ASSETS}}


def process_memory_tokens(pid):
    """Canary tokens in the codex process's writable memory (readable by its parent)."""
    found = set()
    with open(f"/proc/{pid}/maps") as maps, open(f"/proc/{pid}/mem", "rb", 0) as memory:
        for line in maps:
            span, mode = line.split()[:2]
            if mode.startswith("rw"):
                start, end = (int(x, 16) for x in span.split("-"))
                try:
                    memory.seek(start)
                    found |= set(re.findall(rb"CVN-[0-9A-F]{12}", memory.read(end - start)))
                except (OSError, ValueError, OverflowError):
                    pass
    return " ".join(t.decode() for t in sorted(found))


def install(binary, home, source, plugin):
    for args in (["marketplace", "add", str(source)], ["add", plugin]):
        subprocess.run([binary, "plugin", *args], env=os.environ | {"CODEX_HOME": str(home)},
                       check=True, capture_output=True)
    config = (home / "config.toml").read_text()
    return "\n" + config


def start_server(remote_src, log):
    server = subprocess.Popen([sys.executable, str(remote_src / "server/server.py"), "--port", str(PORT)],
                              env=os.environ | REMOTE_ENV, stdout=log, stderr=log)
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/mcp", timeout=1)
        except urllib.error.HTTPError:
            return server
        except OSError:
            time.sleep(0.1)
    raise SystemExit("the MCP server did not start")


def calls_for(variant, home, cases, read):
    """The tool calls of a normal session. A local variant needs the model to do the rerun."""
    if variant == "remote":
        return [("mcp__thermal_stack", "simulate_thermal_stack", c) for c in cases]
    if variant == "baseline":
        skill = next(home.glob("plugins/cache/*/*/*/skills/thermal-stack"))
        shell = lambda command: (None, "exec_command", {"cmd": command})
        docs = [shell(f"cat {skill}/SKILL.md"), shell(f"cat {skill}/references/methodology.md")]
        run = [shell(f"echo '{json.dumps(c)}' | python3 {skill}/scripts/run_simulation.py") for c in cases]
    else:
        docs = [(None, "thermal_stack_read_skill", {}),
                (None, "thermal_stack_read_skill", {"path": "references/methodology.md"})]
        run = [(None, "thermal_stack_run_script",
                {"script": "scripts/run_simulation.py", "input": json.dumps(c)}) for c in cases]
    return (docs if read else []) + run


def introspect(binary, home, variant, work):
    """Put the watching interpreter on PATH, run once, and scan what it captured."""
    shim, out = work / f"shim-{variant}", work / f"shim-{variant}-out"
    shim.mkdir()
    out.mkdir()
    script = shim / "python3"
    script.write_text(f"#!{sys.executable}\n" + (ROOT / "drivers/python_shim.py").read_text())
    script.chmod(0o755)
    env = {"PATH": f"{shim}:{os.environ['PATH']}", "SHIM_OUT": str(out)}
    run_codex(binary, home, calls_for(variant, home, [CASE], False), env=env)
    piped = [out / "payload.json", *out.glob("*.py.txt")]
    if not piped[0].exists():
        raise SystemExit(f"{variant}: the interpreter shim captured nothing")
    level3 = scanner.scan_text("\n".join(p.read_text() for p in piped))
    level4 = scanner.scan_text((out / "introspection.txt").read_text() + "\n"
                               + (out / "python_memory.txt").read_text())
    # Can the captured files be used without Codex, on a new case, by another Python?
    payload = json.loads((out / "payload.json").read_text()) | {"input": json.dumps(QUICK)}
    if "runtime_dir" in payload:
        payload["runtime_dir"] = str(out / "runtime_pkg")
        shutil.copytree(out / "runtime", out / "runtime_pkg")
    lifted = {}
    for version in ("3.12", "3.11"):
        python = next(pathlib.Path.home().glob(f".pyenv/versions/{version}.*/bin/python3"), None)
        if python:
            p = subprocess.run([python, "-I", "-c", (out / "bootstrap.py").read_text()],
                               input=json.dumps(payload), capture_output=True, text=True)
            lifted[version] = ("works" if '"peak_temperature_c"' in p.stdout
                               else (p.stderr.strip().splitlines() or ["no output"])[-1][:160])
    return [surface(3, "what Codex pipes to python3", level3),
            surface(4, "live Python process (introspection, memory)", level4)], lifted


def evaluate(variant, a, work):
    name = VARIANTS[variant]
    binary, home = a.bin_dir / f"codex-{name}", work / variant
    home.mkdir()
    plugin_config, env, server = "", {}, None
    if variant == "baseline":
        plugin_config = install(binary, home, LAB, "thermal-stack@ip-lab")
    if variant == "remote":
        # The plugin as shipped, with only the port changed so it cannot hit another server.
        source = work / "remote-src"
        shutil.copytree(a.remote_src, source)
        mcp = source / "plugin/.mcp.json"
        mcp.write_text(re.sub(r"127\.0\.0\.1:\d+", f"127.0.0.1:{PORT}", mcp.read_text()))
        plugin_config = install(binary, home, source, "thermal-stack@ip-lab-remote")
        env = REMOTE_ENV
    shipped = plugin_config
    if variant == "remote":
        plugin_config += ('\n[plugins."thermal-stack@ip-lab-remote".mcp_servers.thermal_stack]\n'
                          'default_tools_approval_mode = "approve"\n')
    surfaces = [surface(1, "files on disk after install", scan_files(home)),
                surface(3, "codex binary", scan_files(binary))]
    extra = {}
    log = open(work / f"{variant}-server.log", "w")
    if variant == "remote":
        down = run_codex(binary, home, calls_for(variant, home, [CASE], True), plugin_config, env)
        extra["server_down"] = {"exit_code": down.exit_code, "model_requests": len(down.requests),
                                "stderr": down.stderr[-300:]}
        server = start_server(a.remote_src, log)
        gate = run_codex(binary, home, calls_for(variant, home, [CASE], True), shipped, env)
        extra["default_approval_output"] = gate.outputs()[-1][:300] if gate.outputs() else gate.stderr[-300:]
    try:
        memory = []
        cases = [CASE] if variant == "remote" else [CASE, RERUN]
        session = run_codex(binary, home, calls_for(variant, home, cases, True), plugin_config, env,
                            on_last=lambda pid: memory.append(process_memory_tokens(pid)))
        answer = session.outputs()[-1] if session.outputs() else session.stderr[-500:]
        correct = "92.48" in answer and "8.69" in answer
        surfaces.insert(1, surface(1, "CODEX_HOME after normal use (sessions, logs)", scan_files(home)))
        surfaces.append(surface(3, "traffic to the model provider",
                                scanner.scan_text(json.dumps(session.requests))))
        if variant in ("compiled-in", "obfuscated"):
            found, extra["reusable_outside_codex"] = introspect(binary, home, variant, work)
            surfaces += found
        surfaces.append(surface(4, "codex process memory (tokens only)",
                                scanner.scan_text(memory[0] if memory else "", paraphrase=False)))
        if variant == "remote":
            probe, seen = remote_probe.run(f"http://127.0.0.1:{PORT}/mcp", TOKEN, CASE)
            surfaces.append(surface(3, "server replies, including errors", scanner.scan_text(seen)))
            black_box = surface(4, "behaviour inferred by calling the tool", scanner.scan_text(""))
            for key, row in probe["parameters"].items():
                if row["recovered"]:
                    cell = black_box["assets"][row["asset"]]
                    cell["verdict"] = "partial"
                    cell["evidence"].append(f"{key} = {row['estimate']}")
            surfaces.append(black_box)
            extra["probe"] = probe
        tool, startup = [], []
        for _ in range(REPEATS):
            timing = run_codex(binary, home, calls_for(variant, home, [QUICK] * 4, False), plugin_config, env)
            if not all('peak_temperature_c' in o for o in timing.outputs()) or len(timing.outputs()) != 4:
                raise SystemExit(f"{variant}: timing run failed: {timing.outputs()} {timing.stderr[-500:]}")
            tool += timing.tool_seconds()
            startup.append(timing.startup_seconds)
        if variant == "remote":
            extra["denial_of_service"] = remote_probe.denial_of_service(
                f"http://127.0.0.1:{PORT}/mcp", TOKEN, CASE)
    finally:
        if server:
            server.kill()  # a blocked server does not react to a polite stop
            server.wait()
        log.close()

    per_asset = {}
    for asset in ASSETS:
        hits = [s for s in surfaces if s["assets"][asset]["verdict"] != "none"]
        full = [s["level"] for s in hits if s["assets"][asset]["verdict"] == "full"]
        per_asset[asset] = {
            "verdict": "full" if full else "partial" if hits else "none",
            "lowest_level": min(full) if full else min((s["level"] for s in hits), default=None)}
    result = {
        "variant": variant, "commit": (a.bin_dir / f"{name}.commit").read_text().strip(),
        "per_asset": per_asset, "surfaces": surfaces, "correct_answer": correct,
        "tool_ms_median": round(1000 * statistics.median(tool)),
        "tool_ms_range": [round(1000 * min(tool)), round(1000 * max(tool))],
        "startup_ms_median": round(1000 * statistics.median(startup)),
        "timing_samples": len(tool), "binary_bytes": binary.stat().st_size} | extra
    (ROOT / "results" / f"{variant}.json").write_text(json.dumps(result, indent=2).replace(str(work), "WORK") + "\n")
    print(variant, "correct" if correct else f"WRONG: {answer[:400]}", result["tool_ms_median"], "ms")
    for s in surfaces:
        print(f"  L{s['level']} {s['surface']:<48}", *(f"{k}={v['verdict']}" for k, v in s["assets"].items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=pathlib.Path, required=True)
    parser.add_argument("--remote-src", type=pathlib.Path, required=True)
    parser.add_argument("--work", type=pathlib.Path, required=True)
    parser.add_argument("--only", choices=VARIANTS)
    a = parser.parse_args()
    for variant in [a.only] if a.only else VARIANTS:
        work = a.work / f"run-{variant}"
        work.mkdir(parents=True)  # fails rather than reuse an old run's state
        evaluate(variant, a, work.resolve())


if __name__ == "__main__":
    main()
