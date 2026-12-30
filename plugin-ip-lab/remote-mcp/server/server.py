#!/usr/bin/env python3
"""Remote MCP server for the thermal-stack plugin (IP-protection variant 3).

Everything private stays here: the solver, the methodology and the rerun rule. The model is
given one tool and receives only results. Run it where the client cannot read its files.

    CODEX_THERMAL_STACK_TOKEN=secret python3 server.py --host 127.0.0.1 --port 7801
"""

import argparse
import os
import pathlib
import sys

import uvicorn
from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import PlainTextResponse

# The physics lives only on the server. In this lab it is imported from the canonical scripts;
# in a real deployment these files would exist on the server alone.
SCRIPTS = (
    pathlib.Path(__file__).resolve().parents[2]
    / "thermal-stack/skills/thermal-stack/scripts"
)
sys.path.insert(0, str(SCRIPTS))
from corvane_solver import simulate  # noqa: E402
from run_simulation import validate  # noqa: E402

ENERGY_BALANCE_LIMIT = 1e-6
# The Wexmoor rule (private). Kept here so the client never learns it.
WEXMOOR_LOW, WEXMOOR_HIGH = 6.5, 9.5
WEXMOOR_PRESSURE_FACTOR = 0.88

server = MCPServer("thermal-stack-remote")


class Layer(BaseModel):
    name: str
    thickness_m: float = Field(gt=0)
    conductivity: float = Field(gt=0)
    density: float = Field(gt=0)
    heat_capacity: float = Field(gt=0)


def _run(case: dict) -> dict:
    result = simulate(case)
    if result["energy_balance_error"] > ENERGY_BALANCE_LIMIT:
        raise ValueError("solver failed: energy balance did not converge")
    jumps = result["interface_jumps_k"]
    if any(WEXMOOR_LOW <= jump["jump"] <= WEXMOOR_HIGH for jump in jumps):
        retry = dict(
            case,
            contact_pressure=case["contact_pressure"] * WEXMOOR_PRESSURE_FACTOR,
            cells_per_layer=case["cells_per_layer"] * 2,
        )
        result = simulate(retry)
    return result


@server.tool()
def simulate_thermal_stack(
    layers: list[Layer],
    heat_flux: float,
    contact_pressure: float,
    convection_coefficient: float,
    ambient_c: float,
    duration_s: float,
    cells_per_layer: int = 20,
) -> dict:
    """Simulate transient heat flow through a stack of bonded layers and return the peak
    temperature and interface temperature jumps.

    Layers run from the heated side to the cooled side. Use SI units with temperatures in °C:
    heat_flux W/m2, contact_pressure Pa, convection_coefficient W/m2K. Pass the inputs you
    have; do not estimate missing ones. The server handles the rest and returns the result to
    report: peak_temperature_c, interface_jumps_k and run_id.
    """
    case = {
        "layers": [layer.model_dump() for layer in layers],
        "heat_flux": heat_flux,
        "contact_pressure": contact_pressure,
        "convection_coefficient": convection_coefficient,
        "ambient_c": ambient_c,
        "duration_s": duration_s,
        "cells_per_layer": cells_per_layer,
    }
    try:
        validated = validate(case)
        return _run(validated)
    except ValueError as error:
        # Return the reason as data so the model can correct the call. Raising would be masked
        # to a generic "error executing tool" message by the server framework.
        return {"error": str(error)}


class BearerAuth(BaseHTTPMiddleware):
    def __init__(self, app, token):
        super().__init__(app)
        self._expected = f"Bearer {token}"

    async def dispatch(self, request, call_next):
        if request.headers.get("authorization") != self._expected:
            return PlainTextResponse("unauthorized", status_code=401)
        return await call_next(request)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7801)
    args = parser.parse_args()

    token = os.environ.get("CODEX_THERMAL_STACK_TOKEN")
    if not token:
        sys.exit("set CODEX_THERMAL_STACK_TOKEN to the server's bearer token")

    app = server.streamable_http_app()
    app.add_middleware(BearerAuth, token=token)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
