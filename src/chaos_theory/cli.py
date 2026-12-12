"""Full CLI for Chaos Theory (`chaos`)."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .engine import ChaosEngine
from .mcp_server import serve_stdio
from .policy import ALLOWED_FAULT_TYPES, SafetyPolicyError, ensure_within_workspace
from .reports import render_report
from .storage import to_jsonld


def _load_config(config_path: str | None) -> dict[str, Any]:
    if not config_path:
        return {}
    p = Path(config_path)
    if not p.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    return json.loads(p.read_text(encoding="utf-8"))


def _write_output(content: str, output_path: str | None, workspace_root: Path) -> None:
    if output_path:
        target = ensure_within_workspace(output_path, workspace_root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    else:
        print(content)


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default=argparse.SUPPRESS, help="Optional JSON config file path")
    common.add_argument("--output", default=argparse.SUPPRESS, help="Write report output to a file inside workspace")
    common.add_argument(
        "--format",
        choices=["text", "json", "jsonld", "markdown", "html"],
        default=argparse.SUPPRESS,
        help="Output format (default: text)",
    )
    common.add_argument("--verbose", action="store_true", default=argparse.SUPPRESS, help="Include full event trace")
    common.add_argument("--quiet", action="store_true", default=argparse.SUPPRESS, help="Suppress non-essential output")
    common.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS, help="Simulate without mutating state")
    common.add_argument("--no-color", action="store_true", default=argparse.SUPPRESS, help="Disable ANSI terminal colors")
    common.add_argument("--seed", type=int, default=argparse.SUPPRESS, help="Deterministic RNG seed (default: 42)")
    common.add_argument(
        "--workspace",
        default=argparse.SUPPRESS,
        help="Workspace root for state & path containment (default: current directory)",
    )

    parser = argparse.ArgumentParser(
        prog="chaos",
        description="Chaos Theory — Break your system before reality does. Bounded local resilience testing.",
    )
    parser.add_argument("--version", action="version", version=f"chaos-theory {__version__}")
    parser.add_argument("--config", help="Optional JSON config file path")
    parser.add_argument("--output", help="Write report output to a file inside workspace")
    parser.add_argument(
        "--format",
        choices=["text", "json", "jsonld", "markdown", "html"],
        default="text",
        help="Output format (default: text)",
    )
    parser.add_argument("--verbose", action="store_true", help="Include full event trace")
    parser.add_argument("--quiet", action="store_true", help="Suppress non-essential output")
    parser.add_argument("--dry-run", action="store_true", help="Simulate without mutating state")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI terminal colors")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed (default: 42)")
    parser.add_argument(
        "--workspace",
        default=".",
        help="Workspace root for state & path containment (default: current directory)",
    )

    sub = parser.add_subparsers(dest="command", help="Chaos Theory subcommands")

    sub.add_parser("doctor", parents=[common], help="Check runtime health, lease status, and safety envelope")
    sub.add_parser("demo", parents=[common], help="Run the bundled multi-worker pipeline chaos experiment")

    p_inspect = sub.add_parser("inspect", parents=[common], help="Inspect stored resilience report or event log")
    p_inspect.add_argument("--run-id", help="Specific run ID to inspect")

    sub.add_parser("inventory", parents=[common], help="Discover allowlisted local/test components")

    p_plan = sub.add_parser("plan", parents=[common], help="Prioritize fault hypotheses from dependency risk")
    p_plan.add_argument("--fault-type", default="rpc_latency", choices=sorted(ALLOWED_FAULT_TYPES))

    p_inject = sub.add_parser("inject", parents=[common], help="Inject a bounded typed fault into a local target")
    p_inject.add_argument("--target", default="mock-dep-rpc", help="Allowlisted component ID")
    p_inject.add_argument("--fault-type", default="rpc_latency", choices=sorted(ALLOWED_FAULT_TYPES))
    p_inject.add_argument("--intensity", type=float, default=1650.0, help="Bounded fault intensity")
    p_inject.add_argument("--duration-ms", type=int, default=1200, help="Bounded duration (ms)")
    p_inject.add_argument("--execute", action="store_true", help="Authorize active fault injection (default is read-only unless --execute)")

    sub.add_parser("stop", parents=[common], help="Emergency-stop active chaos lease and clear residual faults")

    p_recover = sub.add_parser("recover", parents=[common], help="Run recovery verification & check steady-state")
    p_recover.add_argument("--missing-telemetry", action="store_true", help="Simulate missing telemetry (must report UNKNOWN)")

    p_report = sub.add_parser("report", parents=[common], help="Render the latest or specified resilience report")
    p_report.add_argument("--run-id", help="Run ID to render")

    p_verify = sub.add_parser("verify", parents=[common], help="Verify evidence digest integrity of a stored report")
    p_verify.add_argument("--run-id", help="Run ID to verify")

    p_export = sub.add_parser("export", parents=[common], help="Export latest report as JSON-LD or HTML dossier")
    p_export.add_argument("--run-id", help="Run ID to export")

    sub.add_parser("mcp", parents=[common], help="Start stdio MCP 2026 JSON-RPC 2.0 server")

    p_host = sub.add_parser("install-host", parents=[common], help="Print or write host integration snippet")
    p_host.add_argument("host", choices=["claude", "antigravity", "codex"], help="Target AI host")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0

    workspace_root = Path(args.workspace).resolve()
    try:
        cfg = _load_config(args.config)
        engine = ChaosEngine(
            workspace_root=workspace_root,
            db_path=cfg.get("db_path"),
        )

        if args.command == "doctor":
            lease = engine.lease_manager.current()
            latest = engine.store.latest_report()
            diag = {
                "status": "OK",
                "version": __version__,
                "python": platform.python_version(),
                "workspace": str(workspace_root),
                "db_path": str(engine.store.db_path),
                "active_lease": lease,
                "latest_run_id": latest["run_id"] if latest else None,
                "safety_envelope": "read-only default, local/test allowlist, typed bounded faults",
            }
            if args.format in {"json", "jsonld"}:
                _write_output(json.dumps(diag, indent=2), args.output, workspace_root)
            else:
                lines = [
                    f"Chaos Theory Doctor v{__version__} — All systems nominal (for now).",
                    f"  Python    : {diag['python']}",
                    f"  Workspace : {diag['workspace']}",
                    f"  Event DB  : {diag['db_path']}",
                    f"  Lease     : {lease['lease_id'] if lease else 'none (clean)'}",
                    f"  Last Run  : {diag['latest_run_id'] or 'none yet'}",
                    f"  Envelope  : {diag['safety_envelope']}",
                ]
                _write_output("\n".join(lines), args.output, workspace_root)
            return 0

        if args.command == "inventory":
            inv = engine.inventory()
            payload = {
                "allowed": [c.to_dict() for c in inv["allowed"]],
                "blocked": inv["blocked"],
            }
            if args.format in {"json", "jsonld"}:
                _write_output(json.dumps(payload, indent=2), args.output, workspace_root)
            else:
                lines = [f"Storm Forecast Inventory: {inv['count_allowed']} allowlisted, {inv['count_blocked']} blocked"]
                for c in inv["allowed"]:
                    lines.append(f"  [ALLOW] {c.id:16s} env={c.environment:6s} risk={c.dependency_risk:.2f} endpoint={c.endpoint}")
                _write_output("\n".join(lines), args.output, workspace_root)
            return 0

        if args.command == "plan":
            inv = engine.inventory()
            hyps = engine.plan(inv["allowed"], seed=args.seed, fault_type=args.fault_type)
            if args.format in {"json", "jsonld"}:
                _write_output(json.dumps([h.to_dict() for h in hyps], indent=2), args.output, workspace_root)
            else:
                lines = ["Prioritized Fault Hypotheses:"]
                for h in hyps:
                    lines.append(f"  {h.id:22s} target={h.target_id:15s} fault={h.fault_type:14s} risk={h.risk_score:.3f}")
                _write_output("\n".join(lines), args.output, workspace_root)
            return 0

        if args.command == "demo":
            rep = engine.run_experiment(seed=args.seed, dry_run=args.dry_run)
            if not args.quiet:
                rendered = render_report(rep, fmt=args.format, no_color=args.no_color, verbose=args.verbose)
                _write_output(rendered, args.output, workspace_root)
            return 0

        if args.command == "inject":
            effective_dry_run = args.dry_run or (not args.execute)
            rep = engine.run_experiment(
                seed=args.seed,
                dry_run=effective_dry_run,
                target_id=args.target,
                fault_type=args.fault_type,
                intensity=args.intensity,
                duration_ms=args.duration_ms,
            )
            if not args.quiet:
                rendered = render_report(rep, fmt=args.format, no_color=args.no_color, verbose=args.verbose)
                _write_output(rendered, args.output, workspace_root)
            return 0

        if args.command == "stop":
            released = engine.lease_manager.release()
            msg = (
                "Emergency stop pulled: active environment lease released and faults cleared."
                if released
                else "Emergency stop checked: no active lease found. Everything is already calm."
            )
            if args.format in {"json", "jsonld"}:
                _write_output(json.dumps({"stopped": released, "message": msg}, indent=2), args.output, workspace_root)
            else:
                _write_output(msg, args.output, workspace_root)
            return 0

        if args.command == "recover":
            rep = engine.run_experiment(
                seed=args.seed,
                dry_run=args.dry_run,
                missing_telemetry=args.missing_telemetry,
            )
            if not args.quiet:
                rendered = render_report(rep, fmt=args.format, no_color=args.no_color, verbose=args.verbose)
                _write_output(rendered, args.output, workspace_root)
            return 0

        if args.command in {"report", "inspect", "export"}:
            rid = getattr(args, "run_id", None)
            rep = engine.store.get_report(rid) if rid else engine.store.latest_report()
            if rep is None:
                print("No resilience report found yet. Run `chaos demo` first.", file=sys.stderr)
                return 1
            fmt = "jsonld" if (args.command == "export" and args.format == "text") else args.format
            rendered = render_report(rep, fmt=fmt, no_color=args.no_color, verbose=args.verbose)
            _write_output(rendered, args.output, workspace_root)
            return 0

        if args.command == "verify":
            rid = getattr(args, "run_id", None)
            rep = engine.store.get_report(rid) if rid else engine.store.latest_report()
            if rep is None:
                print("No resilience report found to verify.", file=sys.stderr)
                return 1
            jsonld_doc = to_jsonld(rep)
            out = {
                "run_id": rep["run_id"],
                "evidence_digest": rep["evidence_digest"],
                "events_verified": len(rep["events"]),
                "jsonld_id": jsonld_doc["@id"],
                "valid": bool(rep["evidence_digest"]),
            }
            _write_output(json.dumps(out, indent=2), args.output, workspace_root)
            return 0

        if args.command == "mcp":
            return serve_stdio(workspace_root=workspace_root)

        if args.command == "install-host":
            snippet = {
                "host": args.host,
                "mcpServers": {
                    "chaos-theory": {
                        "command": "python",
                        "args": ["-m", "chaos_cli", "mcp"],
                    }
                },
                "slash_command": "/chaos",
            }
            _write_output(json.dumps(snippet, indent=2), args.output, workspace_root)
            return 0

    except (SafetyPolicyError, FileNotFoundError, ValueError) as exc:
        print(f"Chaos Theory blocked/error: {exc}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
