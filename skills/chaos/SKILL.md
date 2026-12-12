---
name: chaos
description: >
  Chaos Theory — Break your system before reality does. Bounded neurosymbolic
  chaos engineering for local and test environments with safety bubbles,
  out-of-band watchdogs, guardrail auto-abort, and HTML recovery dossiers.
  Use when asked to stress-test a local pipeline, inject bounded faults,
  verify fallback queues, measure detection lag and MTTR, or audit resilience.
---

# Chaos Theory (`/chaos`)

Break your system before reality does—without touching production.

## Quick Commands

- Terminal CLI: `chaos demo` (or `python -m chaos_cli demo`)
- Slash command in Claude / Antigravity / Codex: `/chaos`
- Safe dry-run preview: `chaos --dry-run demo`
- Dark-mode HTML Dossier: `chaos --format html --output dossier.html demo`
- Emergency stop: `chaos stop`

## Three-Stage Workflow

1. **Storm Forecast & Safety Bubble (`inventory`, `plan`)**:
   Discovers allowlisted local/test components only, hard-blocks non-local or production-tagged endpoints, captures steady-state invariants, and ranks fault hypotheses by dependency risk.
2. **Controlled Chaos & Watchdog (`inject`, `stop`)**:
   Acquires an exclusive environment lease, arms an independent out-of-band watchdog timer, and injects bounded typed faults (`rpc_latency`, `rpc_503`, `worker_kill`, `corrupt_payload`, `quota_exhaustion`). Never executes arbitrary shell strings.
3. **Recovery Race, Blast Radius, Aftermath (`recover`, `report`)**:
   Trips guardrail auto-abort on threshold breach, runs mandatory `finally` cleanup, verifies post-cleanup steady-state restoration (marking missing telemetry `UNKNOWN`, never healthy), and outputs Detection Lag, MTTR, Blast Radius, and an evidence-linked JSON-LD / HTML dossier.

## Safety Rules

- Read-only by default (`--execute` required for active `inject` outside `demo`).
- Never target production, live, or non-local endpoints.
- Always inspect `scripts/run_chaos_probe.py`, `references/worked_examples.md`, and `assets/default_targets.json` before writing custom probes.
