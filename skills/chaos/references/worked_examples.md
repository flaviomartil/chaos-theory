# Chaos Theory — Worked Examples

## Example 1: Bundled Multi-Worker Pipeline Demo

Command:
```bash
chaos --no-color demo
```

Expected Output Shape:
- `Status`: `PASSED`
- `Target`: `mock-dep-rpc` (`rpc_latency`)
- `Guardrail`: `TRIPPED` (latency > 1200ms or error_rate > 0.25)
- `Steady State`: `YES` | `Residual Faults`: `0`
- `MTTR`: `< 2000 ms`

## Example 2: Missing Telemetry Must Report UNKNOWN

Command:
```bash
chaos --no-color recover --missing-telemetry
```

Expected Output Shape:
- `Status`: `UNKNOWN`
- `Steady State`: `UNKNOWN` (never falsely marked `YES` when telemetry is absent)

## Example 3: Blocked Production Target

Any component with `environment="production"` or tag `"prod"` or non-local host (such as `https://api.example.com`) is rejected by `is_safe_local_target()` during `inventory` and never reaches fault injection.
