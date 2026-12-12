"""SQLite WAL event log and canonical JSON-LD export."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import ChaosEvent, RecoveryReport


def _iso_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class ChaosEventStore:
    """Append-only SQLite WAL event store for Chaos Theory experiments."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self) -> None:
        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS chaos_events (
                        seq INTEGER PRIMARY KEY AUTOINCREMENT,
                        event_id TEXT NOT NULL UNIQUE,
                        run_id TEXT NOT NULL,
                        phase TEXT NOT NULL,
                        kind TEXT NOT NULL,
                        message TEXT NOT NULL,
                        timestamp TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        digest TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS chaos_reports (
                        run_id TEXT PRIMARY KEY,
                        status TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        report_json TEXT NOT NULL,
                        evidence_digest TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_events_run_id ON chaos_events(run_id)"
                )
        finally:
            conn.close()

    def append_event(
        self,
        *,
        run_id: str,
        phase: str,
        kind: str,
        message: str,
        payload: dict[str, Any] | None = None,
    ) -> ChaosEvent:
        ts = _iso_utc()
        data = payload or {}
        event_id = f"evt-{uuid.uuid4().hex[:12]}"
        canonical = json.dumps(
            {
                "event_id": event_id,
                "run_id": run_id,
                "phase": phase,
                "kind": kind,
                "message": message,
                "timestamp": ts,
                "payload": data,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        event = ChaosEvent(
            event_id=event_id,
            run_id=run_id,
            phase=phase,
            kind=kind,
            message=message,
            timestamp=ts,
            payload=data,
            digest=digest,
        )
        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    """
                    INSERT INTO chaos_events
                    (event_id, run_id, phase, kind, message, timestamp, payload_json, digest)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event.event_id,
                        event.run_id,
                        event.phase,
                        event.kind,
                        event.message,
                        event.timestamp,
                        json.dumps(event.payload, sort_keys=True),
                        event.digest,
                    ),
                )
        finally:
            conn.close()
        return event

    def save_report(self, report: RecoveryReport) -> None:
        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO chaos_reports
                    (run_id, status, created_at, report_json, evidence_digest)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        report.run_id,
                        report.status,
                        report.created_at,
                        json.dumps(report.to_dict(), sort_keys=True),
                        report.evidence_digest,
                    ),
                )
        finally:
            conn.close()

    def get_report(self, run_id: str) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT report_json FROM chaos_reports WHERE run_id = ?", (run_id,)
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        return json.loads(row["report_json"])

    def latest_report(self) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT report_json FROM chaos_reports ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        return json.loads(row["report_json"])

    def list_events(self, run_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            if run_id:
                rows = conn.execute(
                    "SELECT * FROM chaos_events WHERE run_id = ? ORDER BY seq ASC LIMIT ?",
                    (run_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM chaos_events ORDER BY seq DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        finally:
            conn.close()
        return [
            {
                "event_id": r["event_id"],
                "run_id": r["run_id"],
                "phase": r["phase"],
                "kind": r["kind"],
                "message": r["message"],
                "timestamp": r["timestamp"],
                "payload": json.loads(r["payload_json"]),
                "digest": r["digest"],
            }
            for r in rows
        ]


def to_jsonld(report: RecoveryReport | dict[str, Any]) -> dict[str, Any]:
    """Export a resilience report as canonical JSON-LD."""
    data = report.to_dict() if isinstance(report, RecoveryReport) else dict(report)
    return {
        "@context": {
            "@vocab": "https://schema.org/",
            "chaos": "https://chaos-theory.dev/ns#",
            "runId": "chaos:runId",
            "hypothesisId": "chaos:hypothesisId",
            "faultType": "chaos:faultType",
            "detectionLagMs": "chaos:detectionLagMs",
            "mttrMs": "chaos:mttrMs",
            "blastRadius": "chaos:blastRadius",
            "residualFaults": "chaos:residualFaults",
            "steadyStateRestored": "chaos:steadyStateRestored",
            "evidenceDigest": "chaos:evidenceDigest",
        },
        "@type": "chaos:ResilienceExperiment",
        "@id": f"urn:chaos-theory:run:{data['run_id']}",
        "name": f"Chaos Theory Resilience Experiment ({data['run_id']})",
        "dateCreated": data["created_at"],
        "runId": data["run_id"],
        "hypothesisId": data["hypothesis_id"],
        "targetId": data["target_id"],
        "faultType": data["fault_type"],
        "status": data["status"],
        "dryRun": data["dry_run"],
        "detectionLagMs": data["detectionLagMs"] if "detectionLagMs" in data else data["detection_lag_ms"],
        "mttrMs": data["mttr_ms"],
        "blastRadius": data["blast_radius"],
        "residualFaults": data["residual_faults"],
        "steadyStateRestored": data["steady_state_restored"],
        "guardrailTripped": data["guardrail_tripped"],
        "guardrailReason": data["guardrail_reason"],
        "watchdogArmed": data["watchdog_armed"],
        "watchdogTriggered": data["watchdog_triggered"],
        "evidenceDigest": data["evidence_digest"],
        "components": data["components"],
        "hypotheses": data["hypotheses"],
        "samples": data["samples"],
        "events": data["events"],
    }
