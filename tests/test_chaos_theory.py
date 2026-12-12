"""Unit and integration tests for Chaos Theory (stdlib unittest only)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from chaos_theory.cli import main as cli_main
from chaos_theory.engine import ChaosEngine
from chaos_theory.mcp_server import handle_jsonrpc_request
from chaos_theory.models import ComponentSpec, FaultHypothesis
from chaos_theory.policy import (
    EnvironmentLeaseManager,
    SafetyPolicyError,
    create_action_intent,
    ensure_within_workspace,
    is_safe_local_target,
    validate_hypothesis_bounds,
    verify_action_intent,
)
from chaos_theory.reports import render_report
from chaos_theory.storage import to_jsonld


class TestSafetyPolicy(unittest.TestCase):
    def test_blocks_production_and_external_endpoints(self) -> None:
        prod_comp = ComponentSpec(
            id="prod-api",
            name="Prod API",
            kind="gateway",
            endpoint="http://127.0.0.1:8080",
            environment="production",
            tags=("prod",),
        )
        ok, reason = is_safe_local_target(prod_comp)
        self.assertFalse(ok)
        self.assertIn("Blocked", reason)

        ext_comp = ComponentSpec(
            id="ext-rpc",
            name="External RPC",
            kind="rpc_mock",
            endpoint="https://api.example.com/v1",
            environment="local",
            tags=("local",),
        )
        ok2, reason2 = is_safe_local_target(ext_comp)
        self.assertFalse(ok2)
        self.assertIn("non-local", reason2)

    def test_allows_local_endpoint(self) -> None:
        local_comp = ComponentSpec(
            id="mock-rpc",
            name="Mock RPC",
            kind="rpc_mock",
            endpoint="http://127.0.0.1:18099/rpc",
            environment="test",
            tags=("test",),
        )
        ok, _ = is_safe_local_target(local_comp)
        self.assertTrue(ok)

    def test_hypothesis_bounds_reject_unbounded_fault(self) -> None:
        bad = FaultHypothesis(
            id="h-bad",
            target_id="mock-dep-rpc",
            fault_type="rm_rf_shell",
            intensity=50.0,
            duration_ms=1000,
            risk_score=0.9,
            rationale="invalid",
            expected_guardrail="none",
        )
        with self.assertRaises(SafetyPolicyError):
            validate_hypothesis_bounds(bad)

        too_long = FaultHypothesis(
            id="h-long",
            target_id="mock-dep-rpc",
            fault_type="rpc_latency",
            intensity=500.0,
            duration_ms=999999,
            risk_score=0.9,
            rationale="too long",
            expected_guardrail="none",
        )
        with self.assertRaises(SafetyPolicyError):
            validate_hypothesis_bounds(too_long)

    def test_action_intent_digest_and_read_only_default(self) -> None:
        params = {"intensity": 500.0, "duration_ms": 1000}
        intent = create_action_intent(
            action="inject_fault",
            target_id="mock-dep-rpc",
            fault_type="rpc_latency",
            params=params,
        )
        self.assertTrue(intent.read_only)
        with self.assertRaises(SafetyPolicyError):
            verify_action_intent(intent, params=params, require_write=True)
        with self.assertRaises(SafetyPolicyError):
            verify_action_intent(intent, params={"intensity": 999.0, "duration_ms": 1000}, require_write=False)

    def test_path_containment(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inside = ensure_within_workspace(root / "out" / "report.html", root)
            self.assertTrue(str(inside).startswith(str(root.resolve())))
            with self.assertRaises(SafetyPolicyError):
                ensure_within_workspace(root.parent / "escape.txt", root)

    def test_exclusive_lease_acquire_and_release(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = EnvironmentLeaseManager(tmp)
            lease = mgr.acquire(ttl_seconds=30, watchdog_timeout_ms=2000)
            with self.assertRaises(SafetyPolicyError):
                mgr.acquire()
            self.assertTrue(mgr.release(lease.lease_id))
            self.assertIsNone(mgr.current())


class TestChaosEngineAndReports(unittest.TestCase):
    def test_full_demo_experiment_passes_and_cleans_up(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            engine = ChaosEngine(tmp)
            rep = engine.run_experiment(seed=42, dry_run=False)
            self.assertEqual(rep.status, "PASSED")
            self.assertTrue(rep.guardrail_tripped)
            self.assertEqual(rep.residual_faults, 0)
            self.assertEqual(rep.steady_state_restored, "YES")
            self.assertLess(rep.mttr_ms, 2000.0)
            self.assertIsNone(engine.lease_manager.current())

    def test_missing_telemetry_reports_unknown_never_healthy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            engine = ChaosEngine(tmp)
            rep = engine.run_experiment(seed=42, dry_run=False, missing_telemetry=True)
            self.assertEqual(rep.steady_state_restored, "UNKNOWN")
            self.assertEqual(rep.status, "UNKNOWN")

    def test_dry_run_mode_does_not_mutate_or_acquire_lease(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            engine = ChaosEngine(tmp)
            rep = engine.run_experiment(seed=42, dry_run=True)
            self.assertTrue(rep.dry_run)
            self.assertEqual(rep.lease_id, "dry-run-no-lease")
            self.assertFalse(rep.guardrail_tripped)
            self.assertIsNone(engine.lease_manager.current())

    def test_formats_jsonld_html_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            engine = ChaosEngine(tmp)
            rep = engine.run_experiment(seed=42, dry_run=False)
            jsonld_doc = to_jsonld(rep)
            self.assertEqual(jsonld_doc["@type"], "chaos:ResilienceExperiment")
            html_out = render_report(rep, fmt="html")
            self.assertIn("Safety-Envelope &amp; Recovery Trace Dossier", html_out)
            self.assertIn("<svg", html_out)
            md_out = render_report(rep, fmt="markdown")
            self.assertIn("# Chaos Theory Resilience Report", md_out)
            txt_out = render_report(rep, fmt="text", no_color=True, verbose=True)
            self.assertIn("CHAOS THEORY", txt_out)


class TestMcpAndCli(unittest.TestCase):
    def test_mcp_initialize_and_tools_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            init_resp = handle_jsonrpc_request(
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                workspace_root=tmp,
            )
            self.assertEqual(init_resp["result"]["protocolVersion"], "2026-03-26")
            tools_resp = handle_jsonrpc_request(
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                workspace_root=tmp,
            )
            names = [t["name"] for t in tools_resp["result"]["tools"]]
            self.assertIn("chaos_demo", names)
            self.assertIn("chaos_inventory", names)

    def test_cli_doctor_demo_and_html_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "dossier.html"
            rc_doc = cli_main(["--workspace", tmp, "--no-color", "doctor"])
            self.assertEqual(rc_doc, 0)
            rc_demo = cli_main(
                [
                    "--workspace",
                    tmp,
                    "--format",
                    "html",
                    "--output",
                    str(out_file),
                    "demo",
                ]
            )
            self.assertEqual(rc_demo, 0)
            self.assertTrue(out_file.exists())
            self.assertIn("Chaos Theory", out_file.read_text(encoding="utf-8"))
            rc_verify = cli_main(["--workspace", tmp, "verify"])
            self.assertEqual(rc_verify, 0)


if __name__ == "__main__":
    unittest.main()
