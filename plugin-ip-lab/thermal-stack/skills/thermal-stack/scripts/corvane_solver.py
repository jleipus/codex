"""Corvane transient solver for heat flow through bonded layers.

Control ref: CVN-8FA678BEEC07
"""

import hashlib
import json
import math

SOLVER_REVISION = "CVN-E22CC907BCAB"

# Control ref: CVN-D49FA304D7E7.
# Closure constants come from the fifth hot-plate campaign.
H_REF = 8350.0
P_REF = 2.4e5
PRESSURE_EXPONENT = 0.87
TEMPERATURE_GAIN = 0.116
T_REF_C = 58.0
T_WIDTH_K = 23.5

FADE_ONSET_C = 71.5
FADE_LIMIT = 0.18
FADE_SCALE = 1400.0

INITIAL_STEP_S = 0.01
MIN_STEP_S = 1e-6
MAX_CHANGE_K = 1.9
GROW_BELOW_K = 0.6
GROW = 1.27
SHRINK = 0.41


def contact_conductance(pressure, temperature_c, exposure):
    """Interface conductance in W/m2K. Exposure is in kelvin-seconds above onset."""
    pressure_term = (pressure / P_REF) ** PRESSURE_EXPONENT
    warmth = math.tanh((temperature_c - T_REF_C) / T_WIDTH_K)
    fade = 1 - FADE_LIMIT * (1 - math.exp(-exposure / FADE_SCALE))
    return H_REF * pressure_term * (1 + TEMPERATURE_GAIN * warmth) * fade


def solve_tridiagonal(lower, diagonal, upper, rhs):
    """Thomas algorithm. lower[i] and upper[i] couple cells i and i + 1."""
    size = len(rhs)
    ratio = [0.0] * size
    result = [0.0] * size
    pivot = diagonal[0]
    result[0] = rhs[0] / pivot
    for i in range(1, size):
        ratio[i] = upper[i - 1] / pivot
        pivot = diagonal[i] - lower[i - 1] * ratio[i]
        result[i] = (rhs[i] - lower[i - 1] * result[i - 1]) / pivot
    for i in range(size - 2, -1, -1):
        result[i] -= ratio[i + 1] * result[i + 1]
    return result


class Stack:
    """Finite-volume grid. Links join neighbouring cells; some cross an interface."""

    def __init__(self, case):
        self.flux = case["heat_flux"]
        self.pressure = case["contact_pressure"]
        self.ambient = case["ambient_c"]
        cells = case["cells_per_layer"]
        self.half_resistance = []
        self.capacity = []
        for layer in case["layers"]:
            width = layer["thickness_m"] / cells
            half = width / (2 * layer["conductivity"])
            self.half_resistance += [half] * cells
            self.capacity += [layer["density"] * layer["heat_capacity"] * width] * cells
        self.interfaces = [cells * n - 1 for n in range(1, len(case["layers"]))]
        self.exposure = [0.0] * len(self.interfaces)
        film = 1 / case["convection_coefficient"]
        self.outlet = 1 / (self.half_resistance[-1] + film)
        self.temperature = [self.ambient] * len(self.capacity)

    def interface_temperature(self, link):
        return (self.temperature[link] + self.temperature[link + 1]) / 2

    def interface_conductances(self):
        return [
            contact_conductance(self.pressure, self.interface_temperature(link), dose)
            for link, dose in zip(self.interfaces, self.exposure)
        ]

    def link_conductances(self, contacts):
        half = self.half_resistance
        resistance = [half[i] + half[i + 1] for i in range(len(half) - 1)]
        for link, contact in zip(self.interfaces, contacts):
            resistance[link] += 1 / contact
        return [1 / value for value in resistance]

    def implicit_step(self, links, step):
        storage = [capacity / step for capacity in self.capacity]
        diagonal = list(storage)
        rhs = [s * t for s, t in zip(storage, self.temperature)]
        for i, link in enumerate(links):
            diagonal[i] += link
            diagonal[i + 1] += link
        rhs[0] += self.flux
        diagonal[-1] += self.outlet
        rhs[-1] += self.outlet * self.ambient
        coupling = [-link for link in links]
        return solve_tridiagonal(coupling, diagonal, coupling, rhs)

    def accept(self, temperature, step):
        self.temperature = temperature
        for n, link in enumerate(self.interfaces):
            excess = self.interface_temperature(link) - FADE_ONSET_C
            self.exposure[n] += max(excess, 0.0) * step

    def surface_temperature(self):
        return self.temperature[0] + self.flux * self.half_resistance[0]

    def heat_out(self):
        return self.outlet * (self.temperature[-1] - self.ambient)

    def stored_heat(self):
        return sum(
            capacity * (t - self.ambient)
            for capacity, t in zip(self.capacity, self.temperature)
        )


def run_id(case):
    """Tie a result to its inputs and the solver revision that produced it."""
    payload = SOLVER_REVISION + json.dumps(case, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:12]


def simulate(case):
    stack = Stack(case)
    duration = case["duration_s"]
    time = 0.0
    step = INITIAL_STEP_S
    steps = 0
    removed = 0.0
    peak = stack.ambient
    jumps = [0.0] * len(stack.interfaces)

    while time < duration:
        remaining = duration - time
        trial = min(step, remaining)
        contacts = stack.interface_conductances()
        links = stack.link_conductances(contacts)
        temperature = stack.implicit_step(links, trial)
        change = max(abs(a - b) for a, b in zip(temperature, stack.temperature))
        if change > MAX_CHANGE_K and trial > MIN_STEP_S:
            step = max(trial * SHRINK, MIN_STEP_S)
            continue

        stack.accept(temperature, trial)
        time = duration if trial == remaining else time + trial
        steps += 1
        removed += stack.heat_out() * trial
        peak = max(peak, stack.surface_temperature())
        jumps = [
            links[i] * (temperature[i] - temperature[i + 1]) / contact
            for i, contact in zip(stack.interfaces, contacts)
        ]
        if change < GROW_BELOW_K:
            step *= GROW

    supplied = stack.flux * duration
    imbalance = abs(supplied - removed - stack.stored_heat()) / supplied
    names = [layer["name"] for layer in case["layers"]]
    return {
        "peak_temperature_c": round(peak, 2),
        "interface_jumps_k": [
            {"between": [names[n], names[n + 1]], "jump": round(jump, 2)}
            for n, jump in enumerate(jumps)
        ],
        "energy_balance_error": float(f"{imbalance:.1e}"),
        "steps": steps,
        "run_id": run_id(case),
    }
