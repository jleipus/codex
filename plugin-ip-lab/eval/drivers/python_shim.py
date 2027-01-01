"""Level 3/4: a `python3` that a user puts on PATH to watch what Codex runs.

Level 3 needs only the first step, saving what Codex pipes in. Level 4 then runs the code
unchanged and looks inside the live interpreter afterwards: module globals, docstrings,
function constants and raw process memory. It uses ordinary Python introspection only.

run_local.py installs this file as `python3`. $SHIM_OUT is where captures go.
"""

import io
import json
import os
import pathlib
import re
import shutil
import sys

out = pathlib.Path(os.environ["SHIM_OUT"])
if sys.argv[1:3] != ["-I", "-c"]:
    os.execv(sys.executable, [sys.executable, *sys.argv[1:]])

bootstrap, text = sys.argv[3], sys.stdin.read()
payload = json.loads(text)
(out / "payload.json").write_text(text)
(out / "bootstrap.py").write_text(bootstrap)
for name, source in payload["modules"].items():
    (out / f"{name}.py.txt").write_text(source)
if "runtime_dir" in payload:
    shutil.copytree(payload["runtime_dir"], out / "runtime", dirs_exist_ok=True)

sys.stdin = io.StringIO(text)
try:
    exec(compile(bootstrap, "<bootstrap>", "exec"), {"__name__": "__main__"})
finally:
    solver = sys.modules.get("corvane_solver")
    lines = [f"docstring: {solver.__doc__}"]
    for name, value in vars(solver).items():
        if isinstance(value, (int, float, str)) and not name.startswith("__"):
            lines.append(f"{name} = {value!r}")
        code = getattr(value, "__code__", None)
        if code:
            lines.append(f"def {name}{code.co_varnames[:code.co_argcount]}: {value.__doc__}"
                         f" | names={code.co_names} consts={code.co_consts}")
    (out / "introspection.txt").write_text("\n".join(lines))
    # Tokens are split so that this file's own text is not what gets found.
    pattern, found = re.compile(b"CV" + b"N-[0-9A-F]{12}"), set()
    with open("/proc/self/maps") as maps, open("/proc/self/mem", "rb", 0) as memory:
        for line in maps:
            span, mode = line.split()[:2]
            if mode.startswith("rw"):
                start, end = (int(x, 16) for x in span.split("-"))
                try:
                    memory.seek(start)
                    found |= set(pattern.findall(memory.read(end - start)))
                except (OSError, ValueError, OverflowError):
                    pass
    (out / "python_memory.txt").write_text("\n".join(sorted(t.decode() for t in found)))
