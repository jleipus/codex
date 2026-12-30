#!/usr/bin/env python3
"""Checks the remote server's physics, validation and the private rerun rule.

Run:  python3 server/test_server.py
"""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import server as srv  # noqa: E402

CASE = json.loads(
    (pathlib.Path(__file__).resolve().parents[2] / "example-input.json").read_text()
)


def test_reference_case_applies_the_rerun_rule():
    # The base example has an interface jump of 7.77 K, inside the Wexmoor band, so the
    # server reruns with reduced pressure and a finer grid and returns the second result.
    result = srv._run(srv.validate(dict(CASE)))
    assert result["peak_temperature_c"] == 92.48, result
    assert result["interface_jumps_k"][0]["jump"] == 8.69, result


def test_low_stress_case_is_returned_as_is():
    calm = dict(CASE, heat_flux=5000)
    result = srv._run(srv.validate(calm))
    assert all(j["jump"] < srv.WEXMOOR_LOW for j in result["interface_jumps_k"]), result


def test_invalid_input_is_reported_not_raised():
    out = srv.simulate_thermal_stack(
        layers=[], heat_flux=1, contact_pressure=1,
        convection_coefficient=1, ambient_c=1, duration_s=1,
    )
    assert "error" in out and "layers" in out["error"], out


if __name__ == "__main__":
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
            passed += 1
    print(f"{passed} passed")
