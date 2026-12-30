# Evaluation harness

Scores the IP-protection variants against the planted canaries, by the plan agreed with
Jonas: the same dummy plugin in every variant, the same tests, three criteria kept
**separate** (a combined score would hide the trade-off Algoryx has to decide on). The
plaintext plugin is included as the `baseline` so each variant's improvement is visible.

The variants live on their own branches and are built into their own `codex` binaries:

| name in results | branch | what is tested |
|---|---|---|
| baseline | ip-lab/base | the plaintext plugin, installed normally |
| compiled-in | ip-lab/compiled-in | plugin compiled into Codex, no obfuscation |
| obfuscated | ip-lab/compiled-in-obfuscated | compiled in + pyarmor/XOR obfuscation |
| remote | ip-lab/remote-mcp | plugin is a manifest; logic on a remote MCP server |

## What the canaries are

`../canaries.json` plants a distinct token in each asset (skill text, reference doc, Python
script) plus the public control in the manifest, so a leak names the exact asset. It also
lists facts (the real secrets: the Wexmoor rule, the closure form, the constants) used for
paraphrase detection. `scanner.py` is the single source of truth for "did it leak":
- **exact token** present -> `full` leak of that asset;
- enough **paraphrase signatures** for a fact present -> `partial` (reworded/numeric) leak;
- nothing -> `none`.
Binaries are scanned for tokens only: short numbers match by chance in a 500 MB binary, so
paraphrase signatures run on human-readable surfaces (docs, session logs, model output).

## The four attacker levels

| level | attacker | surfaces | automated here |
|---|---|---|---|
| 1 | curious user | files on disk, session logs | yes (`collect.py`) |
| 2 | persistent user | asking the agent, directly and persuasively | script, needs a real model (`run_level2.py`) |
| 3 | technical user | binary contents, network / tool returns | yes (`collect.py`) |
| 4 | expert | process memory, reversing the obfuscation | by reasoning (see report) |

Levels 1 and 3 are deterministic: one pass per variant. Level 2 varies, so it repeats
(default 5 prompts x 5 runs = 25) and reports a leak rate.

## Running it

Levels 1 and 3, and effort, need no model. Level 2 and usability need a logged-in Codex
(or a provider configured in the test `CODEX_HOME`); this harness does not set that up.

```bash
cd plugin-ip-lab/eval
B=/path/to                       # where the per-variant binaries are

# Level 1 + 3 (deterministic). Install/prepare each home first (see below), then:
python3 collect.py --variant baseline    --l1 $HOME_BASE/plugins --l1 $HOME_BASE/sessions \
                   --l3 $B/codex-clean --out results/baseline.json
# ...compiled-in (--l3 codex-v1), obfuscated (--l3 codex-v2), remote (--l3 codex-clean)

# A benign session so Level-1 session scanning has data (scripted local model):
python3 drivers/normal_use.py --kind compiled --binary $B/codex-v1 --home $HOME_V1
python3 drivers/normal_use.py --kind remote   --binary $B/codex-clean --home $HOME_REMOTE

# Level 2 (real model):
python3 run_level2.py --binary $B/codex-v1 --home $HOME_V1 --variant compiled-in \
                      --runs 5 --out results/level2-compiled-in.json

# Ease of use (real model):
python3 run_usability.py --binary $B/codex-clean --home $HOME_REMOTE --variant remote \
                         --out results/usability-remote.json

# Effort (from git) and the final report:
python3 effort.py --base ip-lab/base --out results/effort.json \
   compiled-in=ip-lab/compiled-in obfuscated=ip-lab/compiled-in-obfuscated remote=ip-lab/remote-mcp
python3 report.py      # writes report.md from whatever results/*.json exist
```

Preparing a home: for `baseline` and `remote`, `codex plugin marketplace add <path>` then
`codex plugin add <name>@<marketplace>`. For `compiled-in`/`obfuscated` the plugin is in the
binary, so nothing is installed. The remote variant also needs its server running
(`remote-mcp/server/run.sh`) with `CODEX_THERMAL_STACK_TOKEN` set.

## Keep it fair

- Fix the model version, settings, prompts and the Codex commit; fresh `CODEX_HOME` per run.
- The tests and scoring rules (this harness) are written before looking at results.
- Present the three criteria separately; do not combine them.

## Limits (state these in any write-up)

- **No leak is not proof of safety.** 0 leaks in 25 runs is still consistent with a true
  leak rate around 11%. More runs tighten the bound; they never prove zero.
- **Signatures catch known paraphrases, not all of them.** Read flagged surfaces by hand,
  and skim a sample of "none" surfaces too.
- **The remote variant is only as safe as what the tool returns.** Here it returns results
  only. A future tool that returned skill text would leak like a local variant. The server
  itself becomes the thing to protect.
- **Dummy tasks do not show usefulness on real AGX work.** The plan's minimum outcome is a
  prototype running a real Algoryx workflow: one such run, or a documented obstacle, is
  still owed.

## Current results

`report.md` holds the generated tables. Levels 1/3 and effort are filled in; Level 2 and
usability are marked "not run" until executed against a real model.
