<p align="center">
  <img src="assets/logo.png" alt="Chaos Theory Mascot" width="220" />
</p>

<h1 align="center">Chaos Theory</h1>

<p align="center"><em>Break your system before reality does.</em></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="MIT License" /></a>
  <a href="https://github.com/himanshu5trpth/chaos-theory/releases"><img src="https://img.shields.io/badge/version-v0.1.0-orange.svg" alt="Release v0.1.0" /></a>
  <img src="https://img.shields.io/badge/platforms-Claude%20%7C%20Antigravity%20%7C%20Codex%20%7C%20CLI-6b46c1.svg" alt="Supported Platforms" />
  <a href="https://github.com/himanshu5trpth/chaos-theory/actions/workflows/ci.yml"><img src="https://github.com/himanshu5trpth/chaos-theory/actions/workflows/ci.yml/badge.svg" alt="CI Status" /></a>
</p>

Chaos Theory is a neurosymbolic chaos engineering and resilience testing skill. It discovers allowlisted local or test components, prioritizes fault hypotheses from dependency risk scores, injects strictly bounded typed perturbations under an exclusive environment lease and out-of-band watchdog, and verifies steady-state recovery with an evidence-linked HTML dossier and JSON-LD trace.

## Why it matters and who benefits

Production outages rarely happen because a single unit test failed. They happen when a downstream dependency stalls, a worker drops mid-batch, or a fallback queue backs up under load. Waiting for users to discover those failure modes is expensive.

- **Developers** can stress-test local multi-worker pipelines and fallback queues before merging code, without risking production endpoints.
- **Researchers and AI engineers** get deterministic, seeded fault experiments with canonical JSON-LD provenance and measurable Detection Lag and Mean Time To Recovery (MTTR).
- **Students and platform teams** can inspect how guardrails, circuit breakers, and watchdogs contain blast radius in a self-contained sandbox.

## How it works

<p align="center">
  <img src="assets/overview.png" alt="Chaos Theory Quick Overview" width="900" />
</p>

## See it run

<p align="center">
  <img src="assets/demo.gif" alt="Chaos Theory Terminal and HTML Dossier Walkthrough" width="880" />
</p>

Full terminal output from the bundled multi-worker pipeline run is archived in [assets/demo-transcript.txt](assets/demo-transcript.txt).

## Platform packages

| Platform | Entry Point | Discovery / Manifest |
|---|---|---|
| **Claude Code** | `/chaos` | `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `skills/chaos/SKILL.md` |
| **Antigravity** | `/chaos` | `plugin.json`, `.agents/plugins/marketplace.json`, `skills/chaos/SKILL.md` |
| **ChatGPT / Codex** | `/chaos` or `chaos` | `plugin.json`, `skills/chaos/SKILL.md` |
| **Terminal CLI** | `chaos` / `chaos.cmd` | `pyproject.toml`, `src/chaos_cli.py`, `chaos-theory/SKILL.md` |
| **MCP Server** | `chaos mcp` | Stdio MCP 2026 JSON-RPC 2.0 (`src/chaos_theory/mcp_server.py`) |

## Install

### Claude Code
```bash
claude plugin marketplace add himanshu5trpth/chaos-theory
claude plugin install chaos-theory
```

### Antigravity
```bash
git clone https://github.com/himanshu5trpth/chaos-theory.git ~/.gemini/plugins/chaos-theory
```

### ChatGPT / Codex
```bash
git clone https://github.com/himanshu5trpth/chaos-theory.git ~/.codex/skills/chaos-theory
```

### Local Python (editable)
```bash
git clone https://github.com/himanshu5trpth/chaos-theory.git
cd chaos-theory
pip install -e .
```

### Direct ZIP download
Download the repository ZIP from GitHub, extract it, and run `./chaos --help` (Linux/macOS) or `chaos.cmd --help` (Windows). No external Python packages are required for the core engine or tests.

## Quick start

```bash
# Check environment, lease state, and safety envelope
chaos doctor

# Preview the bundled multi-worker pipeline experiment in read-only mode
chaos --dry-run demo

# Run the full bounded fault injection + fallback recovery + aftermath check
chaos demo --verbose

# Generate the dark-mode interactive HTML Safety-Envelope & Recovery Trace Dossier
chaos --format html --output dossier.html demo
```

## Detailed workflow

<p align="center">
  <img src="assets/architecture.png" alt="Chaos Theory Full Component Architecture" width="960" />
</p>

1. **Storm Forecast & Safety Bubble (`inventory`, `plan`)**:
   `inventory` scans local/test components and blocks any endpoint tagged `prod`, `production`, `live`, or pointing to a non-local host. `plan` ranks components by dependency risk score and constructs bounded `FaultHypothesis` objects.
2. **Controlled Chaos & Watchdog (`inject`, `stop`)**:
   Before any perturbation runs, Chaos Theory verifies a SHA-256 digest-bound `ActionIntent`, acquires an exclusive workspace lease (`chaos_env.lease.json`), and arms an independent out-of-band `threading.Timer` watchdog. Only typed perturbations (`rpc_latency`, `rpc_503`, `worker_kill`, `corrupt_payload`, `quota_exhaustion`) are permitted. Arbitrary shell strings are never accepted.
3. **Recovery Race, Blast Radius, Aftermath (`recover`, `report`)**:
   When latency or error rate crosses the guardrail envelope, Chaos Theory auto-aborts injection, reroutes queued tasks to `fallback-queue`, and executes mandatory `finally` cleanup to clear faults and release the lease. Post-cleanup verification measures Detection Lag, MTTR, and residual faults. If telemetry is missing, steady-state restoration is reported as `UNKNOWN`, never `YES`.

## Commands and options

| Option / Command | Description |
|---|---|
| `--help`, `--version` | Show CLI usage or installed version |
| `--config <path>` | Load JSON configuration (such as custom `db_path`) |
| `--output <path>` | Write report output to a path inside the workspace |
| `--format {text,json,jsonld,markdown,html}` | Choose output format |
| `--verbose`, `--quiet`, `--no-color` | Control terminal verbosity and ANSI colors |
| `--dry-run`, `--seed <int>` | Read-only preview mode and deterministic RNG seed |
| `doctor` | Verify runtime health, active lease, and safety envelope |
| `inventory`, `plan` | Discover safe local targets and rank fault hypotheses |
| `demo` | Run the bundled multi-worker pipeline resilience experiment |
| `inject`, `stop`, `recover` | Run targeted bounded probes, pull E-stop, or test recovery |
| `report`, `inspect`, `verify`, `export` | Inspect stored runs, verify digests, or export JSON-LD / HTML |
| `mcp`, `install-host {claude,antigravity,codex}` | Start stdio MCP server or print host config |

## Testing

```bash
python -m unittest discover -s tests -v
```

## License

MIT License. Copyright (c) 2026 Himanshu Tripathi. See [LICENSE](LICENSE).
