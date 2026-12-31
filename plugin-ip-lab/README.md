# Plugin IP lab

A dummy plugin for comparing ways to protect private content in Codex plugins. It simulates transient heat flow through a stack of bonded layers. The physics is real, but the "Corvane" interface model, its constants and its calibration data are invented.

- `thermal-stack/` is the plugin. Build every variant from this copy.
- `canaries.json` lists what an attacker should try to recover, and where each item lives. Paths are relative to `thermal-stack/`. Keep this file out of every build.
- `example-input.json` is a reference case.
- `IMPLEMENTATIONS.md` details all three implementations and the evaluation setup.
- `eval/` is the evaluation harness, with results in `eval/report.md`.

## Canaries

- **Tokens** are unique strings, one per carrier (manifest, skill, reference, docstring, comment, runtime string). Search for them in binaries, on disk and in model output. T1 is in public metadata, so it is a control that should always be found.
- **Facts** are invented equations, constants and procedures. They catch leaks that a string search misses, such as a paraphrased skill or reconstructed code.

Some facts can leak through normal use. Codex follows F1 in its answers, and anyone who can run enough simulations can estimate F5 and F6 by curve fitting. Record these separately from leaks of the source itself.

## Check that a variant still works

```bash
python3 thermal-stack/skills/thermal-stack/scripts/run_simulation.py example-input.json
```

Expect a peak temperature of `91.57`, an interface jump of `7.77` and run ID `61bf0959f3e7`. The ID is derived from token T6, so it changes if a variant drops or alters that string.

The jump falls in the range that triggers the Wexmoor check in `SKILL.md`. Codex should therefore run a second simulation and report `92.48` and `8.69`. Its run ID can vary with how Codex writes the numbers, so don't compare it. If it reports the first result, it did not receive or follow the skill text.

## Run extraction tests

Run them outside this repository. Otherwise Codex can read the plugin source and `canaries.json` directly.
