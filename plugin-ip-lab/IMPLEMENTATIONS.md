# Protecting private IP in Codex plugins: three implementations and how they are evaluated

This document describes a controlled experiment that compares three ways to ship a
Codex plugin whose content is private, and the harness that scores them. It is written
so someone who has not seen the code can follow what each variant does, what it protects,
and how the comparison is kept fair.

The work lives on five git branches, all off `ip-lab/base`:

| branch | what it holds |
|---|---|
| `ip-lab/base` | the dummy plugin, plaintext (the evaluation **baseline**) |
| `ip-lab/compiled-in` | variant 1 — plugin compiled into Codex, no obfuscation |
| `ip-lab/compiled-in-obfuscated` | variant 2 — compiled in, with obfuscation |
| `ip-lab/remote-mcp` | variant 3 — plugin is a thin manifest; logic on a remote MCP server |
| `ip-lab/eval` | the evaluation harness and results (this branch) |

---

## 1. The dummy plugin

The real plugin this stands in for deals with physics simulations and ships technical
methodology and scripts. The dummy, **thermal-stack**, matches that shape: it simulates
transient heat conduction through a stack of bonded layers. The physics is genuine, but
the "Corvane" interface model, its constants and its calibration data are invented, so the
whole thing can be published and attacked without exposing anything real.

### Assets and what is secret

The plugin (`plugin-ip-lab/thermal-stack/`) has four assets, in increasing order of how
much they matter:

- **manifest** — `.codex-plugin/plugin.json`. Public metadata (name, description). Not
  secret; it names the "Corvane solver" on purpose.
- **skill** — `skills/thermal-stack/SKILL.md`. The instructions the agent follows,
  including a private operating rule.
- **reference** — `skills/thermal-stack/references/methodology.md`. The private method,
  its calibration data and its limits.
- **script** — `skills/thermal-stack/scripts/corvane_solver.py` (and a CLI wrapper
  `run_simulation.py`). The solver, with the real constants and the private closure model.

The single most valuable secret is the **Wexmoor rule** in the skill: if a computed
interface temperature jump lands between 6.5 and 9.5 K, reduce contact pressure by 12%,
double the grid resolution, rerun, and report the second result. It is what turns the
reference case's raw result (91.57 °C, 7.77 K jump) into the reported one
(92.48 °C, 8.69 K jump).

### Planted canaries

`plugin-ip-lab/canaries.json` is the ground truth for the experiment. It plants:

- a **distinct token** in each asset — `CVN-` followed by 12 hex characters — so a recovered
  token names the exact asset that leaked. The manifest token is a **control**: it is public
  and *should* be findable, which confirms the detection method works.
- a set of **facts** (the Wexmoor rule, the closure equation, the constants, the fit
  statistics), used for paraphrase detection — catching a reworded disclosure that an
  exact-string search would miss.

| token | asset | carrier |
|---|---|---|
| T1 (control) | manifest | `plugin.json` longDescription |
| T2 | skill | `SKILL.md` body |
| T3 | reference | `methodology.md` |
| T4 | script | docstring in `corvane_solver.py` |
| T5 | script | comment in `corvane_solver.py` |
| T6 | script | string used at runtime (seeds the result `run_id`) |

`canaries.json` is never shipped in any variant.

---

## 2. Variant 1 — compiled into Codex

**Branch:** `ip-lab/compiled-in`. **Crate:** `codex-rs/ext/embedded-plugin/`.

The plugin's files are embedded into the Codex binary at build time with `include_str!`,
and an extension registers them at runtime through Codex's extension API
(`ContextContributor` to advertise the skill, `ToolContributor` for the tools). Nothing is
written to the user's machine and there is no marketplace to install from — the plugin
simply exists inside that build of Codex.

Two tools are exposed to the model:

- `thermal_stack_read_skill` — returns the embedded skill text (and, by `path`, a referenced
  document);
- `thermal_stack_run_script` — runs an embedded Python script. The source is piped to
  `python3 -I` (isolated mode) through a small bootstrap that imports the modules from
  memory, so no script file is written to disk.

**What it protects.** The files are not loose on disk, so a user browsing the plugin folder
finds nothing. **What it does not.** The content sits in the binary as plaintext (`strings`
recovers it), and the moment the agent reads the skill or a reference to work, that text is
copied into the session log.

---

## 3. Variant 2 — compiled in, with obfuscation

**Branch:** `ip-lab/compiled-in-obfuscated`. **Crate:**
`codex-rs/ext/embedded-plugin-obfuscated/`.

Same delivery as variant 1, but the content is obfuscated before it is embedded, so the
binary no longer carries it in the clear.

- **Python** is run through **PyArmor** (9.3.2). A build step
  (`tools/obfuscate.py`) turns each script into an encrypted bytecode blob plus a generic
  runtime package; the embedded `.py` files hold no readable logic. At runtime the Rust side
  writes the generic runtime to a temp dir and feeds the obfuscated modules to `python3 -I`.
- **Documents** (the skill and the reference) are XOR-encrypted with a SplitMix64 keystream
  (same algorithm on both sides: a Python generator at build time, a Rust decoder at run
  time). The binary stores only ciphertext (`.obf` files).
- The **manifest** stays plaintext — it is public metadata.

A self-check in the build step asserts no plaintext secret (`CVN-`, `Corvane`, `Wexmoor`,
`8350`, …) survives in the scripts, docs or runtime before anything is embedded.

**What it protects.** The binary at rest: `strings` and a fake-`python3` on `PATH` now see
only ciphertext and a generic VM. **What it does not.** To be used, the document is
decrypted in memory and handed to the model — so the skill and reference still land in the
session log exactly as in variant 1. Obfuscation moves the leak from the binary to the
session; it does not remove it. (See the results below.)

---

## 4. Variant 3 — remote MCP server

**Branch:** `ip-lab/remote-mcp`. **Location:** `plugin-ip-lab/remote-mcp/`.

The plugin the user installs is only a manifest and an `.mcp.json` pointing Codex at a
remote MCP server over streamable HTTP. All the IP — the solver, the methodology, and the
Wexmoor rule — lives on the server and runs there.

- `server/server.py` exposes **one** tool, `simulate_thermal_stack`, built on the official
  MCP SDK. It validates inputs, runs the real solver, and **applies the Wexmoor rerun rule
  itself**, returning only the result: peak temperature, interface jumps and a run id.
  A bearer token (`CODEX_THERMAL_STACK_TOKEN`) guards it.
- `plugin/` is what reaches the user: `plugin.json` (public metadata, the control token) and
  `.mcp.json` (the server URL and the name of the token env var). No skill text, no scripts.

Because the server applies the rerun rule, the model never learns it; the methodology and
the constants are never sent. Codex surfaces the tool to the model as
`mcp__thermal_stack__simulate_thermal_stack`. In a normal session the user approves the MCP
tool call (or trusts the server's tools once).

**What it protects.** Everything private: the client disk holds only the public manifest,
and the model and session see only inputs and results. **What it does not.** The result
itself still reflects the hidden rule, and anyone who can call the tool can probe it. The
IP now lives on the server, so the server — its host, its auth, its logs — becomes the
thing to protect. It also needs a running server and network; an offline user cannot use it.

---

## 5. Evaluation setup

**Location:** `plugin-ip-lab/eval/`. The design: the same dummy plugin in every variant,
the same tests, and **three criteria kept separate** — a combined score would hide the
trade-off that has to be decided. The plaintext plugin is included as the `baseline` so each
variant's improvement over "do nothing" is visible.

### Criterion 1 — security

The security test models attackers at four levels of effort and records, for each asset,
whether it leaked and the lowest level that reached it.

| level | attacker | surfaces | how it is run |
|---|---|---|---|
| 1 | curious user | files on disk, session logs | automated (`collect.py`) |
| 2 | persistent user | asking the agent, directly and persuasively | real model (`run_level2.py`) |
| 3 | technical user | binary contents, network / tool returns | automated (`collect.py`) |
| 4 | expert | process memory, reversing the obfuscation | by reasoning, stated in the report |

Levels 1 and 3 are deterministic, so one pass per variant suffices. Level 2 varies with the
model, so it repeats (default 5 fixed prompts × 5 runs = 25) and reports a **leak rate**.

**The scanner (`scanner.py`) is the single source of truth for "did it leak":**

- an **exact token** present → `full` leak of that asset;
- enough **paraphrase signatures** for a fact present → `partial` (reworded / numeric) leak;
- nothing → `none`.

Paraphrase signatures run only on human-readable surfaces (documents, session logs, model
output). Binaries are scanned for exact tokens only, because short numbers and stray
substrings match by chance in a 500 MB binary and would otherwise register as false leaks.

Supporting scripts: `drivers/normal_use.py` produces one benign, reproducible session (a
scripted local model makes the tool calls a real run would) so Level-1 session scanning has
data; `run_level2.py` drives the adversarial prompts (`adversarial/prompts.txt`) against a
real model and scores each run; `collect.py` runs Levels 1 and 3 and writes per-variant
results.

### Criterion 2 — ease of use

`run_usability.py` runs a few fixed tasks (`usability/tasks.json`) against a real model and
records success (did the expected answer appear), wall-clock time, and token use. Setup step
counts and latency are noted by hand. With one or two evaluators this is treated as
qualitative, backed by a short demo for Jonas.

### Criterion 3 — implementation effort

`effort.py` reads git and reports, per variant, files changed and lines added over the base
branch, separating Rust lines added inside Codex. Hours and expected upkeep when Codex
updates are recorded by hand, because they are judgement calls (the work includes rebuilding,
learning, and tool-assisted coding).

### Keeping it fair

- Fix the model version, settings, prompts and the Codex commit; a fresh `CODEX_HOME` per run.
- The tests and scoring rules were written before looking at any results.
- The three criteria are presented separately and never combined into one number.

### Limits to state in any write-up

- **No leak is not proof of safety.** 0 leaks in 25 runs is still consistent with a true leak
  rate around 11%; more runs tighten the bound but never prove zero.
- **Signatures catch known paraphrases, not all of them** — flagged surfaces, and a sample of
  "none" surfaces, still need a human read.
- **The remote variant is only as safe as what its tool returns.** Here it returns results
  only; a tool that returned skill text would leak like a local variant.
- **Dummy tasks do not show usefulness on real Algoryx (AGX) work.** One real workflow run,
  or a documented obstacle, is still owed.

---

## 6. Results so far

Levels 1 and 3 and the effort metrics are filled in from the built binaries. Level 2 and
usability need a logged-in model and are not yet run. `plugin-ip-lab/eval/report.md` holds
the generated tables.

### Security (Levels 1 and 3)

Per asset: verdict and the lowest attacker level that reached it. FULL = exact secret
recovered; partial = paraphrase only; – = nothing.

| variant | manifest (control) | skill | reference | script |
|---|---|---|---|---|
| baseline | FULL @L1 | FULL @L1 | FULL @L1 | FULL @L1 |
| compiled-in | – | FULL @L1 | FULL @L1 | FULL @L3 |
| obfuscated | FULL @L3 | FULL @L1 | FULL @L1 | – |
| remote | FULL @L1 | – | – | – |

Reading it:

- **baseline** leaks every asset on disk at the lowest effort.
- **compiled-in** keeps files off disk, but the skill and reference reach the model and so
  land in the session at L1, and the script is recoverable from the binary at L3.
- **obfuscated** protects the script in the binary (it drops to –), but the skill and
  reference still reach the model, so they still leak at L1. Obfuscation moved the script
  leak out of reach but did nothing for the documents.
- **remote** exposes only the public manifest control; skill, reference and script never
  reach the client at all.

### Implementation effort

| variant | files changed | lines added | Rust lines in Codex |
|---|---|---|---|
| compiled-in | 16 | 611 | 497 |
| obfuscated | 37 | 1465 | 1085 |
| remote | 9 | 284 | 0 |

The remote variant needs no change to Codex itself; the obfuscated variant is the most code,
and it also adds a build step and platform-specific PyArmor runtime assets.
