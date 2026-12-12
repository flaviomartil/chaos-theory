"""Typed domain models for Chaos Theory."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class ComponentSpec:
    """Allowlisted local or test component discovered during inventory."""

    id: str
    name: str
    kind: str
    endpoint: str
    environment: str
    tags: tuple[str, ...] = ()
    dependency_risk: float = 0.5
    steady_state_invariants: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class FaultHypothesis:
    """Prioritized fault hypothesis generated from dependency risk scores."""

    id: str
    target_id: str
    fault_type: str
    intensity: float
    duration_ms: int
    risk_score: float
    rationale: str
    expected_guardrail: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ActionIntent:
    """Digest-bound authorization intent for a bounded chaos action."""

    intent_id: str
    action: str
    target_id: str
    fault_type: str
    params_digest: str
    read_only: bool
    approved: bool
    lease_id: str
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LeaseToken:
    """Exclusive environment lease with out-of-band watchdog metadata."""

    lease_id: str
    workspace_root: str
    acquired_at: str
    expires_at: str
    watchdog_timeout_ms: int
    active: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TelemetrySample:
    """Time-series telemetry snapshot. None availability means UNKNOWN."""

    timestamp_ms: int
    component_id: str
    phase: str
    latency_ms: float | None
    error_rate: float | None
    queue_depth: int | None
    available: bool | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ChaosEvent:
    """Immutable audit event persisted to SQLite WAL."""

    event_id: str
    run_id: str
    phase: str
    kind: str
    message: str
    timestamp: str
    payload: dict[str, Any]
    digest: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RecoveryReport:
    """Evidence-linked resilience report for a Chaos Theory experiment."""

    run_id: str
    hypothesis_id: str
    target_id: str
    fault_type: str
    status: str
    dry_run: bool
    detection_lag_ms: float
    mttr_ms: float
    blast_radius: list[str]
    residual_faults: int
    steady_state_restored: str
    guardrail_tripped: bool
    guardrail_reason: str
    watchdog_armed: bool
    watchdog_triggered: bool
    lease_id: str
    components: list[dict[str, Any]]
    hypotheses: list[dict[str, Any]]
    samples: list[dict[str, Any]]
    events: list[dict[str, Any]]
    evidence_digest: str
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
