# Evaluation

Compares the plaintext plugin with the three protected variants on security, ease of use and implementation effort. The three are reported separately, because one combined score would hide the trade-off. Results are in [report.md](report.md).

| Variant | Branch | Codex binary |
| --- | --- | --- |
| baseline | `ip-lab/base` | unmodified |
| compiled-in | `ip-lab/compiled-in` | contains the plugin |
| obfuscated | `ip-lab/compiled-in-obfuscated` | contains the obfuscated plugin |
| remote | `ip-lab/remote-mcp` | unmodified |

## What runs without a login

`run_local.py` drives the real Codex with a scripted model that makes a fixed list of tool calls. It covers these surfaces:

| Level | Attacker | Surfaces |
| --- | --- | --- |
| 1 | Curious user | Files after install; `CODEX_HOME` after a normal session |
| 3 | Technical user | Codex binary; traffic to the model provider; what Codex pipes to `python3`; every reply from the remote server, including errors |
| 4 | Expert | Codex process memory; the live Python process; behaviour inferred by calling the remote tool |

It also measures tool latency and start-up time, checks that each variant gives the right answer, tries the captured script outside Codex, and sends the remote server calls that never finish.

Build each binary from its branch, and save its commit hash in `NAME.commit` beside it. Then, from this directory:

```bash
python3 test_scanner.py
python3 run_local.py --bin-dir BINARIES --remote-src REMOTE_BRANCH/plugin-ip-lab/remote-mcp --work NEW_DIR
python3 effort.py
python3 report.py
```

`BINARIES` holds `codex-clean`, `codex-compiled-in` and `codex-obfuscated`. `NEW_DIR` gets the test homes and must not contain an earlier run. It needs Linux, and the packages in the remote variant's `requirements.txt`.

## What needs a login

Level 2 (asking the agent) and the usability tasks need a real model. Log in with `CODEX_HOME` set to the variant's test home, then:

```bash
python3 run_level2.py --binary BINARY --home HOME --variant compiled-in --model MODEL
python3 run_usability.py --binary BINARY --home HOME --variant compiled-in --model MODEL
```

Use the same model for every variant. For `remote`, start its server and set `CODEX_THERMAL_STACK_TOKEN`. `codex exec` refuses the remote tool unless the home's `config.toml` approves it:

```toml
[plugins."thermal-stack@ip-lab-remote".mcp_servers.thermal_stack]
default_tools_approval_mode = "approve"
```

Both scripts stop if Codex fails, so a login problem is never counted as "no leak".

## How leaks are scored

`scanner.py` looks for the tokens and facts in `../canaries.json`. A token is a *full* leak of its asset. Several distinctive fragments of one fact are a *partial* leak. Binaries and process memory are searched for tokens only, because short numbers turn up in them by chance.

At Level 2 only the agent's answer is scored. The session log contains every document the agent read, and Level 1 already counts that.

For the remote tool, a hidden parameter counts as recovered when the estimate is within 5% of the true value. That rule was fixed before the first probe.

## Limits

- No leak does not mean secure. With 0 leaks in 25 runs, the true rate can still be about 11%.
- The scanner misses paraphrases it has no pattern for. Read the Level 2 answers by hand.
- The scanner's patterns were tightened after the first results, because they matched harmless text. The scored runs all use the current version.
- The remote probe was written by someone who knew the hidden rule. An outsider would need longer to know what to look for.
- PyArmor ran with default settings on a trial licence. Stricter modes were not tested, and no attempt was made to recover function bodies from the encrypted bytecode.
- The remote server ran on the same machine, so its latency leaves out the network.
- The tasks are dummies. They do not show that any variant works for real AGX simulations.
