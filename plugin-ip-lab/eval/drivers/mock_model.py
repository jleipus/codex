"""A scripted stand-in for the model, and a helper that runs the real codex against it.

It makes a fixed list of tool calls and then stops, so runs are repeatable and need no
login. It cannot be persuaded of anything, so it says nothing about Level 2.
"""

import http.server
import json
import os
import pathlib
import subprocess
import threading
import time

CONFIG = """model="gpt-5"
model_provider="mock"
approval_policy="never"
[model_providers.mock]
name="mock"
base_url="{url}"
wire_api="responses"
request_max_retries=0
stream_max_retries=0
"""
USAGE = {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2,
         "input_tokens_details": None, "output_tokens_details": None}


class MockModel:
    """calls: (namespace or None, tool name, arguments). on_last runs before the final reply."""

    def __init__(self, calls, on_last=None, answer="done"):
        self.calls, self.on_last, self.answer = calls, on_last, answer
        self.requests, self.arrived, self.replied = [], [], []
        model = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(404)
                self.end_headers()

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("content-length", 0)))
                if not self.path.endswith("/responses"):
                    return self.do_GET()
                model.arrived.append(time.monotonic())
                turn = len(model.requests)
                model.requests.append(json.loads(body))
                item = model.item(turn)
                events = [
                    {"type": "response.created", "response": {"id": f"r{turn}"}},
                    {"type": "response.output_item.done", "item": item},
                    {"type": "response.completed", "response": {"id": f"r{turn}", "usage": USAGE}},
                ]
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                for event in events:
                    self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())
                model.replied.append(time.monotonic())

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def item(self, turn):
        if turn < len(self.calls):
            namespace, name, arguments = self.calls[turn]
            item = {"type": "function_call", "call_id": f"c{turn}", "name": name,
                    "arguments": json.dumps(arguments)}
            return item | ({"namespace": namespace} if namespace else {})
        if self.on_last:
            self.on_last()
        return {"type": "message", "role": "assistant", "id": "m",
                "content": [{"type": "output_text", "text": self.answer}]}

    def tool_seconds(self):
        """Time from each tool call to its result coming back, as the model would see it."""
        return [b - a for a, b in zip(self.replied, self.arrived[1:])]

    def outputs(self):
        last = self.requests[-1]["input"] if self.requests else []
        return [json.dumps(i["output"]) for i in last if i.get("type") == "function_call_output"]


def run_codex(binary, home, calls, plugin_config="", env=None, on_last=None, sandbox="read-only"):
    """One fresh `codex exec` session. on_last is called with the codex process id."""
    home = pathlib.Path(home)
    work = home.parent / f"{home.name}-work"
    work.mkdir(exist_ok=True)
    process = []
    model = MockModel(calls, on_last and (lambda: on_last(process[0].pid)))
    (home / "config.toml").write_text(CONFIG.format(url=model.url) + plugin_config)
    started = time.monotonic()
    process.append(subprocess.Popen(
        [str(binary), "exec", "--skip-git-repo-check", "-s", sandbox, "Use the thermal-stack plugin"],
        cwd=work, env=os.environ | {"CODEX_HOME": str(home)} | (env or {}), text=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE))
    try:
        out, err = process[0].communicate(timeout=120)
    except subprocess.TimeoutExpired:
        process[0].kill()
        out, err = process[0].communicate()
    model.server.shutdown()
    model.exit_code, model.stdout, model.stderr = process[0].returncode, out, err
    model.startup_seconds = model.arrived[0] - started if model.arrived else None
    return model
