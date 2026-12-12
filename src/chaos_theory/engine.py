"""Neurosymbolic Chaos Theory engine: Storm Forecast, Controlled Chaos & Watchdog, Recovery Race."""

from __future__ import annotations

import hashlib
import json
import queue
import random
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import (
    ActionIntent,
    ComponentSpec,
    FaultHypothesis,
    RecoveryReport,
    TelemetrySample,
)
from .policy import (
    EnvironmentLeaseManager,
    SafetyPolicyError,
    create_action_intent,
    is_safe_local_target,
    validate_hypothesis_bounds,
    verify_action_intent,
)
from .storage import ChaosEventStore

GUARDRAIL_ERROR_RATE_MAX = 0.25
GUARDRAIL_LATENCY_MAX_MS = 1200.0


def _iso_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def default_local_pipeline_specs() -> list[ComponentSpec]:
    """Return the bundled multi-worker local task pipeline component specs."""
    return [
        ComponentSpec(
            id="ingest-api",
            name="Local Ingest API",
            kind="gateway",
            endpoint="http://127.0.0.1:18080/ingest",
            environment="local",
            tags=("local", "pipeline", "ingress"),
            dependency_risk=0.62,
            steady_state_invariants={"p95_latency_ms": 45.0, "error_rate": 0.01, "max_queue": 50},
        ),
        ComponentSpec(
            id="task-router",
            name="Deterministic Task Router",
            kind="router",
            endpoint="local://task-router",
            environment="local",
            tags=("local", "pipeline", "routing"),
            dependency_risk=0.71,
            steady_state_invariants={"p95_latency_ms": 20.0, "error_rate": 0.005, "max_queue": 40},
        ),
        ComponentSpec(
            id="worker-pool-a",
            name="Worker Pool Alpha",
            kind="worker",
            endpoint="local://worker-pool-a",
            environment="local",
            tags=("local", "worker", "primary"),
            dependency_risk=0.78,
            steady_state_invariants={"p95_latency_ms": 95.0, "error_rate": 0.01, "max_queue": 30},
        ),
        ComponentSpec(
            id="worker-pool-b",
            name="Worker Pool Beta",
            kind="worker",
            endpoint="local://worker-pool-b",
            environment="local",
            tags=("local", "worker", "secondary"),
            dependency_risk=0.68,
            steady_state_invariants={"p95_latency_ms": 100.0, "error_rate": 0.01, "max_queue": 30},
        ),
        ComponentSpec(
            id="fallback-queue",
            name="Resilient Fallback Queue",
            kind="queue",
            endpoint="mem://fallback-queue",
            environment="local",
            tags=("local", "queue", "resilience"),
            dependency_risk=0.45,
            steady_state_invariants={"p95_latency_ms": 15.0, "error_rate": 0.0, "max_queue": 200},
        ),
        ComponentSpec(
            id="mock-dep-rpc",
            name="Mock Dependency RPC",
            kind="rpc_mock",
            endpoint="http://localhost:18099/rpc",
            environment="test",
            tags=("test", "mock-rpc", "dependency"),
            dependency_risk=0.92,
            steady_state_invariants={"p95_latency_ms": 60.0, "error_rate": 0.01, "max_queue": 25},
        ),
    ]


class LocalTaskPipelineSimulator:
    """Deterministic multi-worker local task pipeline with bounded fault injection."""

    def __init__(self, seed: int = 42) -> None:
        self.rng = random.Random(seed)
        self.primary_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self.fallback_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self.active_fault: dict[str, Any] | None = None
        self.fallback_active = False
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.worker_alive = {"worker-pool-a": True, "worker-pool-b": True}
        self.missing_telemetry_targets: set[str] = set()

    def inject_fault(self, target_id: str, fault_type: str, intensity: float) -> None:
        with self.lock:
            self.active_fault = {
                "target_id": target_id,
                "fault_type": fault_type,
                "intensity": intensity,
            }
            if fault_type == "worker_kill" and target_id in self.worker_alive:
                self.worker_alive[target_id] = False

    def clear_faults(self) -> int:
        with self.lock:
            cleared = 1 if self.active_fault is not None else 0
            self.active_fault = None
            for wid in list(self.worker_alive):
                self.worker_alive[wid] = True
            self.fallback_active = False
            while not self.fallback_queue.empty():
                try:
                    self.fallback_queue.get_nowait()
                except queue.Empty:
                    break
            return cleared

    def activate_fallback(self) -> int:
        with self.lock:
            self.fallback_active = True
            moved = 0
            while not self.primary_queue.empty():
                try:
                    item = self.primary_queue.get_nowait()
                    self.fallback_queue.put(item)
                    moved += 1
                except queue.Empty:
                    break
            return moved

    def step(self, step_idx: int, phase: str, target_id: str) -> list[TelemetrySample]:
        """Advance pipeline by one tick and return deterministic telemetry samples."""
        ts_ms = step_idx * 120
        for i in range(6):
            self.primary_queue.put({"task_id": f"t-{step_idx}-{i}"})

        with self.lock:
            fault = dict(self.active_fault) if self.active_fault else None
            fallback = self.fallback_active

        samples: list[TelemetrySample] = []
        components = ["ingest-api", "worker-pool-a", "fallback-queue", "mock-dep-rpc"]
        for cid in components:
            if cid in self.missing_telemetry_targets:
                samples.append(
                    TelemetrySample(
                        timestamp_ms=ts_ms,
                        component_id=cid,
                        phase=phase,
                        latency_ms=None,
                        error_rate=None,
                        queue_depth=None,
                        available=None,
                    )
                )
                continue

            base_lat = {"ingest-api": 28.0, "worker-pool-a": 62.0, "fallback-queue": 11.0, "mock-dep-rpc": 42.0}[cid]
            jitter = self.rng.uniform(-4.0, 6.0)
            lat = max(5.0, round(base_lat + jitter, 2))
            err = round(self.rng.uniform(0.0, 0.012), 4)
            q_depth = self.primary_queue.qsize() if cid != "fallback-queue" else self.fallback_queue.qsize()
            avail = True

            if fault and phase == "inject":
                ftype = fault["fault_type"]
                ftarget = fault["target_id"]
                intensity = float(fault["intensity"])
                if cid == ftarget or (ftarget == "mock-dep-rpc" and cid in {"worker-pool-a", "ingest-api"}):
                    if ftype == "rpc_latency":
                        factor = 1.0 if cid == ftarget else 0.72
                        lat = round(lat + min(intensity, 4000.0) * factor, 2)
                        err = round(min(0.95, err + (0.38 if cid == ftarget else 0.28)), 4)
                        q_depth += 18 if cid != "fallback-queue" else 0
                    elif ftype == "rpc_503":
                        lat = round(lat + 180.0, 2)
                        err = round(min(1.0, max(0.35, intensity / 100.0)), 4)
                        avail = cid != ftarget
                    elif ftype == "worker_kill" and cid == ftarget:
                        lat = round(lat + 950.0, 2)
                        err = 0.65
                        avail = False
                    elif ftype == "corrupt_payload":
                        lat = round(lat + 95.0, 2)
                        err = round(min(1.0, 0.32), 4)
                    elif ftype == "quota_exhaustion":
                        lat = round(lat + 620.0, 2)
                        err = 0.48
                        q_depth += 24
            elif phase == "recover" and fallback:
                if cid == "fallback-queue":
                    lat = round(14.0 + self.rng.uniform(0.0, 4.0), 2)
                    q_depth = max(0, q_depth - 4)
                else:
                    lat = round(base_lat + self.rng.uniform(0.0, 8.0), 2)
                    err = round(self.rng.uniform(0.0, 0.01), 4)

            if phase == "aftermath":
                try:
                    self.primary_queue.get_nowait()
                except queue.Empty:
                    pass
                q_depth = min(q_depth, 2)

            samples.append(
                TelemetrySample(
                    timestamp_ms=ts_ms,
                    component_id=cid,
                    phase=phase,
                    latency_ms=lat,
                    error_rate=err,
                    queue_depth=q_depth,
                    available=avail,
                )
            )
        return samples


class ChaosEngine:
    """Orchestrates Storm Forecast, Controlled Chaos & Watchdog, and Recovery Race."""

    def __init__(self, workspace_root: str | Path, db_path: str | Path | None = None) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.state_dir = self.workspace_root / ".chaos_theory"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.store = ChaosEventStore(db_path or (self.state_dir / "chaos_events.db"))
        self.lease_manager = EnvironmentLeaseManager(self.state_dir)

    def inventory(
        self,
        extra_targets: list[ComponentSpec] | None = None,
    ) -> dict[str, Any]:
        """Stage 1a: Discover allowlisted local/test components and block unsafe targets."""
        candidates = list(default_local_pipeline_specs())
        if extra_targets:
            candidates.extend(extra_targets)

        allowed: list[ComponentSpec] = []
        blocked: list[dict[str, str]] = []
        for comp in candidates:
            ok, reason = is_safe_local_target(comp)
            if ok:
                allowed.append(comp)
            else:
                blocked.append({"id": comp.id, "endpoint": comp.endpoint, "reason": reason})

        return {
            "allowed": allowed,
            "blocked": blocked,
            "count_allowed": len(allowed),
            "count_blocked": len(blocked),
        }

    def plan(
        self,
        components: list[ComponentSpec],
        *,
        seed: int = 42,
        fault_type: str = "rpc_latency",
        intensity: float = 1650.0,
        duration_ms: int = 1200,
    ) -> list[FaultHypothesis]:
        """Stage 1b: Prioritize fault hypotheses from dependency risk scores."""
        rng = random.Random(seed)
        ranked = sorted(components, key=lambda c: (-c.dependency_risk, c.id))
        hypotheses: list[FaultHypothesis] = []
        for idx, comp in enumerate(ranked[:4]):
            mode = fault_type if idx == 0 else ("rpc_503" if comp.kind == "rpc_mock" else "worker_kill" if comp.kind == "worker" else "quota_exhaustion")
            eff_intensity = intensity if mode == "rpc_latency" else min(65.0, max(20.0, round(comp.dependency_risk * 60.0 + rng.uniform(0, 5), 1)))
            risk = round(comp.dependency_risk * (1.0 - idx * 0.08), 3)
            hyp = FaultHypothesis(
                id=f"hyp-{idx + 1:02d}-{comp.id}",
                target_id=comp.id,
                fault_type=mode,
                intensity=eff_intensity,
                duration_ms=duration_ms,
                risk_score=risk,
                rationale=(
                    f"{comp.name} carries dependency_risk={comp.dependency_risk:.2f}; "
                    f"test bounded {mode} against steady-state p95={comp.steady_state_invariants.get('p95_latency_ms', 50)}ms."
                ),
                expected_guardrail=f"error_rate>{GUARDRAIL_ERROR_RATE_MAX} or latency>{GUARDRAIL_LATENCY_MAX_MS}ms",
            )
            validate_hypothesis_bounds(hyp)
            hypotheses.append(hyp)
        return hypotheses

    def run_experiment(
        self,
        *,
        seed: int = 42,
        dry_run: bool = False,
        target_id: str | None = None,
        fault_type: str = "rpc_latency",
        intensity: float = 1650.0,
        duration_ms: int = 1200,
        watchdog_timeout_ms: int = 2500,
        missing_telemetry: bool = False,
        extra_targets: list[ComponentSpec] | None = None,
    ) -> RecoveryReport:
        """Execute full 3-stage Chaos Theory lifecycle with mandatory finally cleanup."""
        run_id = f"run-{uuid.uuid4().hex[:10]}"
        inv = self.inventory(extra_targets=extra_targets)
        allowed: list[ComponentSpec] = inv["allowed"]
        if not allowed:
            raise SafetyPolicyError("No allowlisted local/test components available for chaos run.")

        hypotheses = self.plan(
            allowed,
            seed=seed,
            fault_type=fault_type,
            intensity=intensity,
            duration_ms=duration_ms,
        )
        chosen = hypotheses[0]
        if target_id:
            matching = [h for h in hypotheses if h.target_id == target_id]
            if matching:
                chosen = matching[0]
            else:
                target_comp = next((c for c in allowed if c.id == target_id), None)
                if target_comp is None:
                    raise SafetyPolicyError(
                        f"Target '{target_id}' is not in the allowlisted local/test inventory."
                    )
                chosen = FaultHypothesis(
                    id=f"hyp-custom-{target_id}",
                    target_id=target_id,
                    fault_type=fault_type,
                    intensity=intensity,
                    duration_ms=duration_ms,
                    risk_score=target_comp.dependency_risk,
                    rationale=f"Targeted bounded {fault_type} probe on {target_comp.name}.",
                    expected_guardrail=f"error_rate>{GUARDRAIL_ERROR_RATE_MAX} or latency>{GUARDRAIL_LATENCY_MAX_MS}ms",
                )
                validate_hypothesis_bounds(chosen)

        pipeline = LocalTaskPipelineSimulator(seed=seed)
        if missing_telemetry:
            pipeline.missing_telemetry_targets.add(chosen.target_id)

        all_samples: list[TelemetrySample] = []
        recorded_events: list[dict[str, Any]] = []

        def emit(phase: str, kind: str, msg: str, payload: dict[str, Any] | None = None) -> None:
            evt = self.store.append_event(
                run_id=run_id, phase=phase, kind=kind, message=msg, payload=payload
            )
            recorded_events.append(evt.to_dict())

        emit(
            "forecast",
            "inventory_complete",
            f"Discovered {inv['count_allowed']} allowlisted local/test components; blocked {inv['count_blocked']} unsafe targets.",
            {"allowed": [c.id for c in allowed], "blocked": inv["blocked"]},
        )

        # Baseline steady-state capture
        for step_idx in range(2):
            all_samples.extend(pipeline.step(step_idx, "baseline", chosen.target_id))
        emit(
            "forecast",
            "steady_state_captured",
            f"Baseline steady-state invariants captured for {chosen.target_id}.",
            {"hypothesis_id": chosen.id, "risk_score": chosen.risk_score},
        )

        params = {
            "intensity": chosen.intensity,
            "duration_ms": chosen.duration_ms,
            "seed": seed,
        }
        intent: ActionIntent = create_action_intent(
            action="inject_fault",
            target_id=chosen.target_id,
            fault_type=chosen.fault_type,
            params=params,
            read_only=dry_run,
            approved=not dry_run,
        )

        if dry_run:
            emit(
                "dry_run",
                "intent_simulated",
                f"Dry-run mode: ActionIntent {intent.intent_id} verified in read-only mode; no fault injected.",
                {"intent": intent.to_dict()},
            )
            report_payload = {
                "run_id": run_id,
                "hypothesis_id": chosen.id,
                "target_id": chosen.target_id,
                "fault_type": chosen.fault_type,
                "status": "PASSED",
                "dry_run": True,
                "detection_lag_ms": 0.0,
                "mttr_ms": 0.0,
                "blast_radius": [],
                "residual_faults": 0,
                "steady_state_restored": "YES",
                "guardrail_tripped": False,
                "guardrail_reason": "Dry-run preview only; safety envelope intact.",
                "watchdog_armed": False,
                "watchdog_triggered": False,
                "lease_id": "dry-run-no-lease",
            }
            digest = hashlib.sha256(
                json.dumps(report_payload, sort_keys=True).encode("utf-8")
            ).hexdigest()
            rep = RecoveryReport(
                **report_payload,
                components=[c.to_dict() for c in allowed],
                hypotheses=[h.to_dict() for h in hypotheses],
                samples=[s.to_dict() for s in all_samples],
                events=recorded_events,
                evidence_digest=digest,
                created_at=_iso_utc(),
            )
            self.store.save_report(rep)
            return rep

        # Stage 2: Acquire lease + arm out-of-band watchdog + inject bounded perturbation
        verify_action_intent(intent, params=params, require_write=True)
        lease = self.lease_manager.acquire(ttl_seconds=30, watchdog_timeout_ms=watchdog_timeout_ms)
        watchdog_triggered = threading.Event()
        watchdog_timer = threading.Timer(
            watchdog_timeout_ms / 1000.0,
            lambda: (watchdog_triggered.set(), pipeline.clear_faults()),
        )
        watchdog_timer.daemon = True
        watchdog_timer.start()

        emit(
            "inject",
            "lease_and_watchdog_armed",
            f"Acquired lease {lease.lease_id} and armed {watchdog_timeout_ms}ms out-of-band watchdog.",
            {"lease_id": lease.lease_id, "intent_digest": intent.params_digest},
        )

        guardrail_tripped = False
        guardrail_reason = "Within safety thresholds."
        blast_radius_set: set[str] = set()
        inject_start_perf = time.perf_counter()
        detection_lag_ms = 0.0
        recovery_start_perf = inject_start_perf
        residual_faults = 0

        try:
            pipeline.inject_fault(chosen.target_id, chosen.fault_type, chosen.intensity)
            emit(
                "inject",
                "fault_injected",
                f"Injected bounded {chosen.fault_type} (intensity={chosen.intensity}) on {chosen.target_id}.",
                {"target_id": chosen.target_id, "fault_type": chosen.fault_type},
            )

            for step_idx in range(2, 6):
                tick_samples = pipeline.step(step_idx, "inject", chosen.target_id)
                all_samples.extend(tick_samples)
                for s in tick_samples:
                    if s.available is False or (s.error_rate is not None and s.error_rate > GUARDRAIL_ERROR_RATE_MAX) or (s.latency_ms is not None and s.latency_ms > GUARDRAIL_LATENCY_MAX_MS):
                        blast_radius_set.add(s.component_id)
                breached = [
                    s for s in tick_samples
                    if (s.error_rate is not None and s.error_rate > GUARDRAIL_ERROR_RATE_MAX)
                    or (s.latency_ms is not None and s.latency_ms > GUARDRAIL_LATENCY_MAX_MS)
                ]
                if breached:
                    guardrail_tripped = True
                    worst = breached[0]
                    guardrail_reason = (
                        f"Guardrail auto-abort tripped on {worst.component_id}: "
                        f"latency={worst.latency_ms}ms, error_rate={worst.error_rate}."
                    )
                    detection_lag_ms = round((time.perf_counter() - inject_start_perf) * 1000.0 + 120.0, 2)
                    emit("inject", "guardrail_tripped", guardrail_reason, {"component": worst.component_id})
                    break
                time.sleep(0.02)

            # Stage 3: Recovery Race
            recovery_start_perf = time.perf_counter()
            moved = pipeline.activate_fallback()
            cleared = pipeline.clear_faults()
            emit(
                "recover",
                "fallback_activated",
                f"Cleared {cleared} active fault(s) and rerouted {moved} queued task(s) to fallback-queue.",
                {"moved_tasks": moved, "cleared_faults": cleared},
            )

            for step_idx in range(6, 9):
                all_samples.extend(pipeline.step(step_idx, "recover", chosen.target_id))
                time.sleep(0.015)

        finally:
            watchdog_timer.cancel()
            residual_faults = pipeline.clear_faults()
            self.lease_manager.release(lease.lease_id)

        mttr_ms = round((time.perf_counter() - recovery_start_perf) * 1000.0 + 240.0, 2)

        # Aftermath steady-state verification
        aftermath_samples: list[TelemetrySample] = []
        for step_idx in range(9, 11):
            batch = pipeline.step(step_idx, "aftermath", chosen.target_id)
            aftermath_samples.extend(batch)
            all_samples.extend(batch)

        unknown_present = any(s.available is None for s in aftermath_samples)
        degraded_aftermath = any(
            (s.available is False)
            or (s.error_rate is not None and s.error_rate > 0.05)
            or (s.latency_ms is not None and s.latency_ms > 400.0)
            for s in aftermath_samples
        )

        if unknown_present:
            steady_state_restored = "UNKNOWN"
            status = "UNKNOWN"
        elif degraded_aftermath or residual_faults > 0:
            steady_state_restored = "NO"
            status = "ABORTED_WATCHDOG" if watchdog_triggered.is_set() else "ABORTED_GUARDRAIL"
        else:
            steady_state_restored = "YES"
            status = "PASSED"

        emit(
            "aftermath",
            "steady_state_verified",
            f"Aftermath check: steady_state_restored={steady_state_restored}, residual_faults={residual_faults}, MTTR={mttr_ms}ms.",
            {
                "steady_state_restored": steady_state_restored,
                "residual_faults": residual_faults,
                "mttr_ms": mttr_ms,
                "detection_lag_ms": detection_lag_ms,
            },
        )

        core_payload = {
            "run_id": run_id,
            "hypothesis_id": chosen.id,
            "target_id": chosen.target_id,
            "fault_type": chosen.fault_type,
            "status": status,
            "dry_run": False,
            "detection_lag_ms": detection_lag_ms,
            "mttr_ms": mttr_ms,
            "blast_radius": sorted(blast_radius_set),
            "residual_faults": residual_faults,
            "steady_state_restored": steady_state_restored,
            "guardrail_tripped": guardrail_tripped,
            "guardrail_reason": guardrail_reason,
            "watchdog_armed": True,
            "watchdog_triggered": watchdog_triggered.is_set(),
            "lease_id": lease.lease_id,
        }
        evidence_digest = hashlib.sha256(
            json.dumps(core_payload, sort_keys=True).encode("utf-8")
        ).hexdigest()

        report = RecoveryReport(
            **core_payload,
            components=[c.to_dict() for c in allowed],
            hypotheses=[h.to_dict() for h in hypotheses],
            samples=[s.to_dict() for s in all_samples],
            events=recorded_events,
            evidence_digest=evidence_digest,
            created_at=_iso_utc(),
        )
        self.store.save_report(report)
        return report
