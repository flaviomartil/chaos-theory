"""Stdio MCP 2026 JSON-RPC 2.0 server for Chaos Theory."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .engine import ChaosEngine
from .policy import SafetyPolicyError
from .storage import to_jsonld

MCP_PROTOCOL_VERSION = "2026-03-26"

TOOLS = [
    {
        "name": "chaos_inventory",
        "description": "Discover allowlisted local/test components and block non-local or production-tagged targets.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "chaos_plan",
        "description": "Prioritize bounded fault hypotheses from dependency risk scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "integer", "default": 42},
                "fault_type": {"type": "string", "default": "rpc_latency"},
            },
        },
    },
    {
        "name": "chaos_demo",
        "description": "Run the bundled multi-worker local task pipeline chaos experiment and return the resilience report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "integer", "default": 42},
                "dry_run": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "chaos_inject",
        "description": "Execute a bounded typed fault injection on an allowlisted local/test component.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_id": {"type": "string"},
                "fault_type": {"type": "string", "default": "rpc_latency"},
                "intensity": {"type": "number", "default": 1650.0},
                "dry_run": {"type": "boolean", "default": True},
            },
            "required": ["target_id"],
        },
    },
    {
        "name": "chaos_stop",
        "description": "Emergency-stop any active chaos lease in the workspace.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "chaos_report",
        "description": "Fetch the latest or specified resilience report as JSON-LD.",
        "inputSchema": {
            "type": "object",
            "properties": {"run_id": {"type": "string"}},
        },
    },
]


def handle_jsonrpc_request(
    request: dict[str, Any],
    *,
    workspace_root: str | Path = ".",
) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 message and return a response dict (or None for notifications)."""
    method = request.get("method", "")
    req_id = request.get("id")
    params = request.get("params") or {}

    if req_id is None and method.startswith("notifications/"):
        return None

    engine = ChaosEngine(workspace_root=workspace_root)

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "serverInfo": {"name": "chaos-theory", "version": __version__},
                "capabilities": {"tools": {}, "resources": {}},
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "resources/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "resources": [
                    {
                        "uri": "chaos://latest-report",
                        "name": "Latest Resilience Report (JSON-LD)",
                        "mimeType": "application/ld+json",
                    }
                ]
            },
        }

    if method == "resources/read":
        uri = params.get("uri", "")
        if uri == "chaos://latest-report":
            latest = engine.store.latest_report()
            content = json.dumps(to_jsonld(latest), indent=2) if latest else "{}"
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "contents": [
                        {"uri": uri, "mimeType": "application/ld+json", "text": content}
                    ]
                },
            }

    if method == "tools/call":
        tool_name = params.get("name", "")
        args = params.get("arguments") or {}
        try:
            if tool_name == "chaos_inventory":
                inv = engine.inventory()
                payload = {
                    "allowed": [c.to_dict() for c in inv["allowed"]],
                    "blocked": inv["blocked"],
                }
            elif tool_name == "chaos_plan":
                inv = engine.inventory()
                hyps = engine.plan(
                    inv["allowed"],
                    seed=int(args.get("seed", 42)),
                    fault_type=str(args.get("fault_type", "rpc_latency")),
                )
                payload = {"hypotheses": [h.to_dict() for h in hyps]}
            elif tool_name == "chaos_demo":
                rep = engine.run_experiment(
                    seed=int(args.get("seed", 42)),
                    dry_run=bool(args.get("dry_run", False)),
                )
                payload = rep.to_dict()
            elif tool_name == "chaos_inject":
                rep = engine.run_experiment(
                    target_id=str(args["target_id"]),
                    fault_type=str(args.get("fault_type", "rpc_latency")),
                    intensity=float(args.get("intensity", 1650.0)),
                    dry_run=bool(args.get("dry_run", True)),
                )
                payload = rep.to_dict()
            elif tool_name == "chaos_stop":
                released = engine.lease_manager.release()
                payload = {"stopped": released}
            elif tool_name == "chaos_report":
                rid = args.get("run_id")
                rep = engine.store.get_report(rid) if rid else engine.store.latest_report()
                payload = to_jsonld(rep) if rep else {"error": "No resilience report found."}
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Unknown tool '{tool_name}'."},
                }
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2)}]
                },
            }
        except SafetyPolicyError as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "isError": True,
                    "content": [{"type": "text", "text": f"SafetyPolicyError: {exc}"}],
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method '{method}' not found."},
    }


def serve_stdio(workspace_root: str | Path = ".") -> int:
    """Run blocking stdio JSON-RPC 2.0 loop."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_jsonrpc_request(req, workspace_root=workspace_root)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0
