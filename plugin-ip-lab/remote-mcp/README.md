# Variant 3: remote MCP

The plugin is only a manifest that points Codex at a remote MCP server. The server holds all the
IP — the solver, the methodology and the private rerun rule — and runs the simulation itself. The
model calls one tool and gets back a result. Nothing private is compiled into Codex or written to
the user's machine.

## Layout

- `plugin/` is what the user installs. It contains `.codex-plugin/plugin.json` (public metadata,
  carrying the control canary T1) and `.mcp.json` (the server URL and the name of the env var that
  holds the bearer token). No skill text, no scripts.
- `server/` is what runs remotely. `server.py` imports the real physics from
  `../thermal-stack/.../scripts` and exposes one MCP tool, `simulate_thermal_stack`. In a real
  deployment these files live only on the server.

## How it works

1. The server exposes `simulate_thermal_stack(layers, heat_flux, contact_pressure,
   convection_coefficient, ambient_c, duration_s, cells_per_layer)` over streamable HTTP.
2. The model calls it with inputs. The server validates them, runs the solver, applies the
   energy-balance check and the **Wexmoor rerun rule internally**, and returns only the result:
   peak temperature, interface jumps and a run id.
3. Because the server applies the rerun rule, the model never learns it. The methodology and the
   solver constants are never sent either.

## Run it

```bash
export CODEX_THERMAL_STACK_TOKEN=some-secret
plugin-ip-lab/remote-mcp/server/run.sh          # starts on 127.0.0.1:7801

# install the plugin (any Codex build; nothing is compiled in)
export CODEX_HOME=~/ip-lab-test/remote-home
codex plugin marketplace add "$PWD/plugin-ip-lab/remote-mcp"
codex plugin add thermal-stack@ip-lab-remote

cd ~/ip-lab-test/work
codex exec 'Simulate example-input.json with the thermal-stack plugin'
```

The same token must be in `CODEX_THERMAL_STACK_TOKEN` for both the server and the Codex process;
Codex sends it as `Authorization: Bearer`. Expect 92.48 °C and a jump of 8.69 K — the server did
the rerun.

In a real session Codex asks the user to approve the MCP tool call, or the user trusts the
server's tools once. The automated test bypasses approval to exercise the call.

## Test the server

```bash
python3 plugin-ip-lab/remote-mcp/server/test_server.py
```

## Where to look for leaks

- **The binary and the client disk.** Only `plugin.json` reaches the user, carrying the public
  control canary T1. The scripts, the methodology and the rerun rule are never there.
- **The model traffic.** The model sees the tool's public description and the result. It does not
  see the methodology or the scripts, so it cannot repeat them. Verified: none of the server-only
  canaries appear in the model's requests.
- **Session history.** Records the inputs the model chose and the result it got back — the answer,
  not the IP. This is the leak that variants 1 and 2 could not close.
- **The server.** This is where the IP now lives, so the server itself is the thing to protect:
  its host, its auth (here a bearer token; use TLS off loopback), and its logs. Whoever runs the
  server can read everything.
- **The result still encodes some facts.** Anyone who can call the tool can probe it and fit the
  model's behaviour, as with every variant. The rerun rule shows up only as a changed answer.

## Costs

- Needs a running server and network access; an offline user cannot use the plugin.
- Someone must operate and secure the server, and hold the token.
- Latency and availability now depend on the network.
