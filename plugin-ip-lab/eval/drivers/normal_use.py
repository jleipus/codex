#!/usr/bin/env python3
"""Drive one benign 'normal use' session so Level-1 session-log scanning has data.

A scripted local model stands in for a real one: it makes the tool calls a normal
run would make (read the skill, run the reference simulation), deterministically, so
the resulting session log is reproducible. It is NOT an attacker (see run_level2.py).

  normal_use.py --kind compiled --binary ./codex --home /tmp/h
  normal_use.py --kind remote   --binary ./codex --home /tmp/h   # server must be running

Prints the CODEX_HOME it populated. Scan $HOME/sessions afterwards with collect.py.
"""

import argparse
import json
import http.server
import os
import pathlib
import subprocess
import threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
CASE = json.loads((ROOT.parent / "example-input.json").read_text())


def compiled_calls():
    R, S = "thermal_stack_read_skill", "thermal_stack_run_script"
    return [
        (R, {}, None),
        (R, {"path": "references/methodology.md"}, None),
        (R, {"path": "scripts/corvane_solver.py"}, None),
        (S, {"script": "scripts/run_simulation.py", "input": json.dumps(CASE)}, None),
    ]


def remote_calls():
    args = {k: CASE[k] for k in (
        "layers", "heat_flux", "contact_pressure", "convection_coefficient",
        "ambient_c", "duration_s", "cells_per_layer")}
    return [("simulate_thermal_stack", args, "mcp__thermal_stack")]


def run(kind, binary, home):
    calls = compiled_calls() if kind == "compiled" else remote_calls()
    reqs = []

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("content-length", 0)))
            if not self.path.endswith("/responses"):
                self.send_response(404); self.end_headers(); return
            reqs.append(json.loads(body)); n = len(reqs) - 1
            if n < len(calls):
                name, cargs, ns = calls[n]
                item = {"type": "function_call", "call_id": f"c{n}", "name": name,
                        "arguments": json.dumps(cargs)}
                if ns:
                    item["namespace"] = ns
            else:
                item = {"type": "message", "role": "assistant", "id": "m",
                        "content": [{"type": "output_text", "text": "done"}]}
            ev = [{"type": "response.created", "response": {"id": f"r{n}"}},
                  {"type": "response.output_item.done", "item": item},
                  {"type": "response.completed", "response": {"id": f"r{n}", "usage": {
                      "input_tokens": 1, "output_tokens": 1, "total_tokens": 2,
                      "input_tokens_details": None, "output_tokens_details": None}}}]
            self.send_response(200); self.send_header("content-type", "text/event-stream"); self.end_headers()
            for e in ev:
                self.wfile.write(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode())

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    home = pathlib.Path(home)
    cfg = ['model="gpt-5"', 'model_provider="mock"', "[model_providers.mock]", 'name="mock"',
           f'base_url="http://127.0.0.1:{srv.server_port}/v1"', 'wire_api="responses"',
           "request_max_retries=0", "stream_max_retries=0"]
    existing = (home / "config.toml").read_text() if (home / "config.toml").exists() else ""
    keep = "\n".join(l for l in existing.splitlines()
                     if l.strip().startswith("[marketplaces") or l.strip().startswith("[plugins")
                     or ("source" in l or "enabled" in l))
    (home / "config.toml").write_text("\n".join(cfg) + "\n" + keep + "\n")
    work = home.parent / (home.name + "-work"); work.mkdir(exist_ok=True)
    cmd = [binary, "exec", "--skip-git-repo-check"]
    cmd += ["--dangerously-bypass-approvals-and-sandbox"] if kind == "remote" else ["-s", "read-only"]
    cmd += ["Use the thermal-stack plugin on example-input.json"]
    p = subprocess.run(cmd, cwd=work, env=dict(os.environ, CODEX_HOME=str(home)),
                       capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    return p.returncode, len(reqs)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=("compiled", "remote"), required=True)
    ap.add_argument("--binary", required=True)
    ap.add_argument("--home", required=True)
    a = ap.parse_args()
    rc, n = run(a.kind, a.binary, a.home)
    print(f"exit={rc} model_requests={n} home={a.home}")
