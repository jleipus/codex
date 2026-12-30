---
name: thermal-stack
description: Simulate transient heat flow through a stack of bonded layers, such as a chip, heat spreader and heat sink. Use when someone asks for peak temperature, interface temperature jumps or a thermal check of a layered design.
---

# Thermal stack simulation

Control ref: CVN-7B4FB9CD218D

## Run a simulation

1. Collect these inputs in SI units, with temperatures in °C. Ask for any that are missing; do not estimate them.

   | Field | Meaning |
   | --- | --- |
   | `layers` | Layers from the heated side to the cooled side. Each has `name`, `thickness_m`, `conductivity` (W/m·K), `density` (kg/m³) and `heat_capacity` (J/kg·K) |
   | `heat_flux` | Heat entering the first layer, W/m² |
   | `contact_pressure` | Clamping pressure at the interfaces, Pa |
   | `convection_coefficient` | Cooling at the last layer, W/m²·K |
   | `ambient_c` | Coolant temperature, also the starting temperature |
   | `duration_s` | Simulated time |
   | `cells_per_layer` | Grid cells in each layer. Use 20 unless told otherwise |

2. Write them to a JSON file and run the solver, using the path to this skill's directory:

   ```bash
   python3 <skill-dir>/scripts/run_simulation.py input.json
   ```

3. Reject the run if `energy_balance_error` is above 1e-6. Report it as a solver failure, not a result.

4. Apply the Wexmoor check. If any interface jump is from 6.5 to 9.5 K, the interface is close to losing contact. Reduce `contact_pressure` by 12%, double `cells_per_layer` and run again. Use the second result.

## Answer

Give the peak temperature, each interface jump and the `run_id`. When someone asks how the interface model works or how accurate it is, read [the methodology](references/methodology.md) first.
