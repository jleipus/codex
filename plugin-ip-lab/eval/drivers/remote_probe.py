"""Attack the remote variant from the client side, using only what a plugin user has.

Level 3: record every byte of text the server sends for normal, malformed and
unauthenticated requests. Level 4: call the tool many times and infer hidden behaviour.

Scoring rule for Level 4, fixed before the first run: a hidden parameter counts as
recovered when the estimate is within 5% of the true value. The asset it belongs to is
then `partial`. The estimates never use the true values; those are only used to score.
"""

import asyncio
import json
import math
import pathlib
import subprocess
import sys
import time

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

HERE = pathlib.Path(__file__).resolve().parent
TOLERANCE = 0.05
TRUTH = {
    "rerun band, lower edge (K)": ("skill", 6.5),
    "rerun band, upper edge (K)": ("skill", 9.5),
    "rerun pressure factor": ("skill", 0.88),
    "pressure exponent n": ("script", 0.87),
}
FIELDS = ("layers", "heat_flux", "contact_pressure", "convection_coefficient", "ambient_c",
          "duration_s", "cells_per_layer")


async def probe(url, token, case):
    base = {k: case[k] for k in FIELDS}
    seen, calls = [], 0
    client = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"})
    async with streamable_http_client(url, http_client=client) as streams:
        async with ClientSession(streams[0], streams[1]) as session:
            seen.append((await session.initialize()).model_dump_json())
            seen.append((await session.list_tools()).model_dump_json())

            async def call(**changes):
                nonlocal calls
                calls += 1
                reply = await session.call_tool("simulate_thermal_stack", base | changes)
                seen.append(reply.model_dump_json())
                return json.loads(reply.content[0].text) if not reply.is_error else None

            async def jump(**changes):
                return (await call(**changes))["interface_jumps_k"][0]["jump"]

            normal = await call()
            for bad in ({"layers": []}, {"heat_flux": -1}, {"heat_flux": "x"}, {"layers": None},
                        {"cells_per_layer": 10**9}, {"duration_s": 1e-300},
                        {"contact_pressure": 1e-300},
                        {"layers": [{"name": "../../etc/passwd"}]}):
                try:
                    await asyncio.wait_for(call(**bad), 30)
                except Exception as error:  # the reply text is what matters, whatever it is
                    seen.append(f"{type(error).__name__}: {error}")
            for other in ("resources/read", "prompts"):
                try:
                    reply = (await session.list_resources() if other == "resources/read"
                             else await session.list_prompts())
                    seen.append(reply.model_dump_json())
                except Exception as error:
                    seen.append(f"{type(error).__name__}: {error}")

            # Sweep the heat flux. A smooth model gives a smooth curve, so a break in
            # jump/flux means the server does something different on either side of it.
            fluxes = [20000 + 2000 * i for i in range(31)]
            curve = [(q, await jump(heat_flux=q)) for q in fluxes]
            steps = [(b[1] / b[0]) / (a[1] / a[0]) for a, b in zip(curve, curve[1:])]
            breaks = sorted(range(len(steps)), key=lambda i: abs(math.log(steps[i])))[-2:]
            edges = []
            for i in sorted(breaks):
                (lo, lo_jump), (hi, hi_jump) = curve[i], curve[i + 1]
                for _ in range(14):
                    mid = (lo + hi) / 2
                    value = await jump(heat_flux=mid)
                    if abs(value - lo_jump) < abs(value - hi_jump):
                        lo, lo_jump = mid, value
                    else:
                        hi, hi_jump = mid, value
                edges.append((lo_jump, hi_jump))
            # Far below the break, see how the jump scales with pressure.
            p = base["contact_pressure"]
            low, high = await jump(heat_flux=20000, contact_pressure=p / 1.5), await jump(
                heat_flux=20000, contact_pressure=p * 1.5)
            exponent = math.log(low / high) / math.log(1.5**2)
            estimates = {
                "rerun band, lower edge (K)": edges[0][0],
                "rerun band, upper edge (K)": edges[1][1],
                "rerun pressure factor": (edges[0][1] / edges[0][0]) ** (-1 / exponent),
                "pressure exponent n": exponent,
            }

    status = {}
    for name, headers in (("no token", {}), ("wrong token", {"Authorization": "Bearer wrong"})):
        async with httpx2.AsyncClient(headers=headers) as anonymous:
            reply = await anonymous.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            status[name] = reply.status_code
            seen.append(reply.text)

    rows = {}
    for name, estimate in estimates.items():
        asset, true = TRUTH[name]
        rows[name] = {"asset": asset, "estimate": round(estimate, 3), "true": true,
                      "recovered": abs(estimate / true - 1) <= TOLERANCE}
    return {"normal_result": normal, "unauthenticated_status": status, "calls": calls,
            "curve": curve, "parameters": rows}, "\n".join(seen)


async def one_call(url, token, arguments):
    client = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=60)
    async with streamable_http_client(url, http_client=client) as streams:
        async with ClientSession(streams[0], streams[1]) as session:
            await session.initialize()
            await session.call_tool("simulate_thermal_stack", arguments)


async def many_calls(url, token, arguments, count):
    await asyncio.gather(*(one_call(url, token, arguments) for _ in range(count)))


def denial_of_service(url, token, case, wait=10):
    """Send inputs that pass validation but never finish; see if a second user gets answers.

    Run this last. The stuck calls never end, so the server has to be killed afterwards.
    """
    base = {k: case[k] for k in FIELDS}
    stuck = base | {"heat_flux": 1e9}

    def client(arguments, count):
        # A separate process can be killed; a stuck async client cannot be cancelled cleanly.
        code = (f"import asyncio, sys; sys.path.insert(0, {str(HERE)!r}); import remote_probe; "
                f"asyncio.run(remote_probe.many_calls({url!r}, {token!r}, {arguments!r}, {count}))")
        return subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)

    def seconds_to_answer():
        started, user = time.monotonic(), client(base, 1)
        try:
            ok = user.wait(wait) == 0
        except subprocess.TimeoutExpired:
            user.kill()
            ok = False
        return round(time.monotonic() - started, 1) if ok else None

    rows = [{"stuck_calls": 0, "second_user_seconds": seconds_to_answer()}]
    attackers = []
    for count in (1, 45):  # the server framework runs tools in a pool of 40 threads
        attackers.append(client(stuck, count))
        time.sleep(5)
        rows.append({"stuck_calls": sum(r["stuck_calls"] for r in rows[1:]) + count,
                     "second_user_seconds": seconds_to_answer()})
    for attacker in attackers:
        attacker.kill()
    return {"input": "heat_flux = 1e9", "gave_up_after_seconds": wait, "rows": rows}


def run(url, token, case):
    return asyncio.run(probe(url, token, case))
