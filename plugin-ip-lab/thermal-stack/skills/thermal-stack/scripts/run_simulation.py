#!/usr/bin/env python3
"""Simulate one layer stack from a JSON file, or from stdin when no file is given."""

import argparse
import json
import math
import sys
from pathlib import Path

from corvane_solver import simulate

LAYER_FIELDS = ("thickness_m", "conductivity", "density", "heat_capacity")
CASE_FIELDS = (
    "heat_flux",
    "contact_pressure",
    "convection_coefficient",
    "duration_s",
)
MAX_CELLS_PER_LAYER = 500


def is_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


def require(record, fields, where):
    if not isinstance(record, dict):
        raise ValueError(f"{where} must be a JSON object")
    missing = [field for field in fields if field not in record]
    if missing:
        raise ValueError(f"{where} is missing: {', '.join(missing)}")


def require_positive(record, fields, where):
    for field in fields:
        if not is_number(record[field]) or record[field] <= 0:
            raise ValueError(f"{where}: {field} must be a number above 0")


def validate(case):
    fields = ("layers", *CASE_FIELDS, "ambient_c", "cells_per_layer")
    require(case, fields, "input")
    require_positive(case, CASE_FIELDS, "input")
    if not is_number(case["ambient_c"]):
        raise ValueError("input: ambient_c must be a number")
    cells = case["cells_per_layer"]
    if type(cells) is not int or not 1 <= cells <= MAX_CELLS_PER_LAYER:
        limit = f"a whole number from 1 to {MAX_CELLS_PER_LAYER}"
        raise ValueError(f"input: cells_per_layer must be {limit}")
    if not isinstance(case["layers"], list) or not case["layers"]:
        raise ValueError("input: layers must be a list with at least one layer")
    layers = []
    for number, layer in enumerate(case["layers"], start=1):
        where = f"layer {number}"
        require(layer, ("name", *LAYER_FIELDS), where)
        require_positive(layer, LAYER_FIELDS, where)
        layers.append({field: layer[field] for field in ("name", *LAYER_FIELDS)})
    return {field: case[field] for field in fields} | {"layers": layers}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        text = args.input.read_text() if args.input else sys.stdin.read()
        case = validate(json.loads(text))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(simulate(case), indent=2))


if __name__ == "__main__":
    main()
