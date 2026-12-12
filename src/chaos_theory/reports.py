"""Terminal, JSON, JSON-LD, Markdown, and dark-mode HTML Dossier formatters."""

from __future__ import annotations

import html
import json
from typing import Any

from .models import RecoveryReport
from .storage import to_jsonld


def _as_dict(report: RecoveryReport | dict[str, Any]) -> dict[str, Any]:
    return report.to_dict() if isinstance(report, RecoveryReport) else dict(report)


def format_terminal(
    report: RecoveryReport | dict[str, Any],
    *,
    no_color: bool = False,
    verbose: bool = False,
) -> str:
    """Render a crisp, dry, intelligent terminal summary."""
    d = _as_dict(report)
    c_reset = "" if no_color else "\033[0m"
    c_bold = "" if no_color else "\033[1m"
    c_cyan = "" if no_color else "\033[36m"
    c_green = "" if no_color else "\033[32m"
    c_yellow = "" if no_color else "\033[33m"
    c_red = "" if no_color else "\033[31m"
    c_dim = "" if no_color else "\033[2m"

    status = d["status"]
    s_color = c_green if status == "PASSED" else (c_yellow if status == "UNKNOWN" else c_red)

    lines = [
        f"{c_bold}{c_cyan}CHAOS THEORY // Safety-Envelope & Recovery Trace{c_reset}",
        f"{c_dim}Break your system before reality does.{c_reset}",
        "",
        f"  Run ID        : {c_bold}{d['run_id']}{c_reset}",
        f"  Status        : {s_color}{c_bold}{status}{c_reset}" + (" (dry-run)" if d["dry_run"] else ""),
        f"  Target        : {d['target_id']}  |  Fault: {d['fault_type']}",
        f"  Detection Lag : {d['detection_lag_ms']} ms",
        f"  MTTR          : {d['mttr_ms']} ms",
        f"  Blast Radius  : {', '.join(d['blast_radius']) if d['blast_radius'] else 'none (contained)'}",
        f"  Steady State  : {d['steady_state_restored']}  |  Residual Faults: {d['residual_faults']}",
        f"  Guardrail     : {'TRIPPED' if d['guardrail_tripped'] else 'STANDBY'} — {d['guardrail_reason']}",
        f"  Watchdog      : {'ARMED' if d['watchdog_armed'] else 'OFF'} (triggered={d['watchdog_triggered']})",
        f"  Digest        : {c_dim}{d['evidence_digest'][:16]}...{c_reset}",
    ]

    if verbose:
        lines.append("")
        lines.append(f"{c_bold}Event Trace ({len(d['events'])} events):{c_reset}")
        for evt in d["events"]:
            lines.append(
                f"  [{evt['phase'].upper():9s}] {evt['kind']}: {evt['message']}"
            )
    return "\n".join(lines)


def format_markdown(report: RecoveryReport | dict[str, Any]) -> str:
    """Render a clean Markdown resilience report."""
    d = _as_dict(report)
    blast = ", ".join(d["blast_radius"]) if d["blast_radius"] else "None (contained)"
    rows = "\n".join(
        f"| `{e['phase']}` | `{e['kind']}` | {e['message']} | `{e['digest'][:12]}` |"
        for e in d["events"]
    )
    return (
        f"# Chaos Theory Resilience Report (`{d['run_id']}`)\n\n"
        f"- **Status**: `{d['status']}` (dry_run=`{d['dry_run']}`)\n"
        f"- **Target**: `{d['target_id']}` (`{d['fault_type']}`)\n"
        f"- **Detection Lag**: `{d['detection_lag_ms']} ms`\n"
        f"- **MTTR**: `{d['mttr_ms']} ms`\n"
        f"- **Blast Radius**: {blast}\n"
        f"- **Steady-State Restored**: `{d['steady_state_restored']}`\n"
        f"- **Residual Faults**: `{d['residual_faults']}`\n"
        f"- **Guardrail**: `{d['guardrail_tripped']}` — {d['guardrail_reason']}\n"
        f"- **Evidence Digest**: `{d['evidence_digest']}`\n\n"
        f"## Event Trace\n\n"
        f"| Phase | Event | Detail | Digest |\n"
        f"|---|---|---|---|\n"
        f"{rows}\n"
    )


def format_html_dossier(report: RecoveryReport | dict[str, Any]) -> str:
    """Render a self-contained dark-mode interactive HTML Safety-Envelope & Recovery Trace Dossier."""
    d = _as_dict(report)
    jsonld_str = html.escape(json.dumps(to_jsonld(d), indent=2))
    samples = d.get("samples", [])
    # Build SVG polyline for target or worst latency per timestamp
    by_ts: dict[int, float] = {}
    for s in samples:
        ts = int(s["timestamp_ms"])
        lat = float(s["latency_ms"]) if s["latency_ms"] is not None else 0.0
        by_ts[ts] = max(by_ts.get(ts, 0.0), lat)
    ordered_ts = sorted(by_ts.keys())
    max_lat = max([by_ts[t] for t in ordered_ts] + [200.0])
    pts = []
    for idx, t in enumerate(ordered_ts):
        x = 40 + (idx * (680 / max(1, len(ordered_ts) - 1)))
        y = 175 - (by_ts[t] / max_lat) * 140
        pts.append(f"{x:.1f},{y:.1f}")
    polyline_pts = " ".join(pts) if pts else "40,175 720,175"

    status = d["status"]
    badge_color = "#3fb950" if status == "PASSED" else ("#d29922" if status == "UNKNOWN" else "#f85149")

    event_rows = "\n".join(
        f"<tr data-phase='{html.escape(e['phase'])}'>"
        f"<td><span class='pill'>{html.escape(e['phase'])}</span></td>"
        f"<td><code>{html.escape(e['kind'])}</code></td>"
        f"<td>{html.escape(e['message'])}</td>"
        f"<td><code>{html.escape(e['digest'][:12])}</code></td>"
        f"</tr>"
        for e in d["events"]
    )

    hyp_rows = "\n".join(
        f"<tr>"
        f"<td><code>{html.escape(h['id'])}</code></td>"
        f"<td>{html.escape(h['target_id'])}</td>"
        f"<td><code>{html.escape(h['fault_type'])}</code></td>"
        f"<td>{h['risk_score']}</td>"
        f"<td>{html.escape(h['rationale'])}</td>"
        f"</tr>"
        for h in d["hypotheses"]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Chaos Theory — Safety-Envelope &amp; Recovery Trace Dossier ({html.escape(d['run_id'])})</title>
<style>
  :root {{
    --bg: #0d1117;
    --card: #161b22;
    --border: #30363d;
    --text: #e6edf3;
    --muted: #8b949e;
    --accent: #58a6ff;
    --orange: #f0883e;
    --green: #3fb950;
    --red: #f85149;
    --yellow: #d29922;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 28px;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    line-height: 1.5;
  }}
  .container {{ max-width: 1080px; margin: 0 auto; }}
  header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px solid var(--border);
    padding-bottom: 16px;
    margin-bottom: 24px;
  }}
  .title h1 {{ margin: 0; font-size: 24px; letter-spacing: -0.01em; }}
  .title p {{ margin: 4px 0 0; color: var(--muted); font-size: 14px; }}
  .status-badge {{
    padding: 8px 16px;
    border-radius: 999px;
    font-weight: 700;
    font-size: 13px;
    background: rgba(255,255,255,0.06);
    border: 1px solid {badge_color};
    color: {badge_color};
  }}
  .grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 14px;
    margin-bottom: 22px;
  }}
  .card {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px;
  }}
  .metric-label {{ color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.05em; }}
  .metric-value {{ font-size: 26px; font-weight: 700; margin-top: 4px; color: var(--accent); }}
  .metric-sub {{ font-size: 12px; color: var(--muted); margin-top: 2px; }}
  .section-title {{ font-size: 16px; font-weight: 600; margin: 0 0 12px; color: var(--text); }}
  .filter-bar {{ display: flex; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }}
  .btn {{
    background: #21262d;
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 5px 12px;
    cursor: pointer;
    font-size: 12px;
  }}
  .btn.active {{ border-color: var(--orange); color: var(--orange); }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border); }}
  th {{ color: var(--muted); font-weight: 600; font-size: 12px; text-transform: uppercase; }}
  .pill {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    background: rgba(88,166,255,0.14);
    color: var(--accent);
    text-transform: uppercase;
  }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; color: #ffab70; }}
  pre {{
    background: #090c10;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 14px;
    overflow-x: auto;
    font-size: 12px;
    max-height: 260px;
  }}
</style>
</head>
<body>
<div class="container">
  <header>
    <div class="title">
      <h1>Chaos Theory — Safety-Envelope &amp; Recovery Trace Dossier</h1>
      <p>Run <code>{html.escape(d['run_id'])}</code> &bull; Target <code>{html.escape(d['target_id'])}</code> &bull; Fault <code>{html.escape(d['fault_type'])}</code></p>
    </div>
    <div class="status-badge">{html.escape(status)}</div>
  </header>

  <div class="grid">
    <div class="card">
      <div class="metric-label">Detection Lag</div>
      <div class="metric-value">{d['detection_lag_ms']} ms</div>
      <div class="metric-sub">Guardrail: {'TRIPPED' if d['guardrail_tripped'] else 'STANDBY'}</div>
    </div>
    <div class="card">
      <div class="metric-label">Mean Time To Recovery</div>
      <div class="metric-value" style="color: var(--green);">{d['mttr_ms']} ms</div>
      <div class="metric-sub">Fallback queue + cleanup</div>
    </div>
    <div class="card">
      <div class="metric-label">Blast Radius</div>
      <div class="metric-value" style="color: var(--orange);">{len(d['blast_radius'])}</div>
      <div class="metric-sub">{html.escape(', '.join(d['blast_radius']) if d['blast_radius'] else 'Contained')}</div>
    </div>
    <div class="card">
      <div class="metric-label">Steady-State Restored</div>
      <div class="metric-value" style="color: {badge_color};">{html.escape(d['steady_state_restored'])}</div>
      <div class="metric-sub">Residual faults: {d['residual_faults']}</div>
    </div>
  </div>

  <div class="card" style="margin-bottom: 22px;">
    <div class="section-title">Latency &amp; Guardrail Recovery Curve (ms)</div>
    <svg viewBox="0 0 760 210" width="100%" height="210" role="img" aria-label="Recovery latency trace">
      <rect x="0" y="0" width="760" height="210" fill="#090c10" rx="8" />
      <line x1="40" y1="35" x2="40" y2="175" stroke="#30363d" stroke-width="1.5" />
      <line x1="40" y1="175" x2="720" y2="175" stroke="#30363d" stroke-width="1.5" />
      <line x1="40" y1="75" x2="720" y2="75" stroke="#f85149" stroke-dasharray="5,5" stroke-width="1.2" />
      <text x="48" y="69" fill="#f85149" font-size="11">Guardrail Envelope</text>
      <polyline fill="none" stroke="#f0883e" stroke-width="3" points="{polyline_pts}" />
      <text x="40" y="195" fill="#8b949e" font-size="11">Baseline</text>
      <text x="330" y="195" fill="#8b949e" font-size="11">Fault + Guardrail Trip</text>
      <text x="615" y="195" fill="#3fb950" font-size="11">Steady State</text>
    </svg>
  </div>

  <div class="card" style="margin-bottom: 22px;">
    <div class="section-title">Prioritized Fault Hypotheses</div>
    <table>
      <thead><tr><th>ID</th><th>Target</th><th>Fault</th><th>Risk</th><th>Rationale</th></tr></thead>
      <tbody>{hyp_rows}</tbody>
    </table>
  </div>

  <div class="card" style="margin-bottom: 22px;">
    <div class="section-title">Immutable Audit Event Trace</div>
    <div class="filter-bar">
      <button class="btn active" onclick="filterEvents('all', this)">All</button>
      <button class="btn" onclick="filterEvents('forecast', this)">Forecast</button>
      <button class="btn" onclick="filterEvents('inject', this)">Inject</button>
      <button class="btn" onclick="filterEvents('recover', this)">Recover</button>
      <button class="btn" onclick="filterEvents('aftermath', this)">Aftermath</button>
    </div>
    <table>
      <thead><tr><th>Phase</th><th>Kind</th><th>Detail</th><th>Digest</th></tr></thead>
      <tbody id="event-body">{event_rows}</tbody>
    </table>
  </div>

  <div class="card">
    <div class="section-title">Canonical JSON-LD Provenance</div>
    <pre>{jsonld_str}</pre>
  </div>
</div>
<script>
function filterEvents(phase, btn) {{
  document.querySelectorAll('.filter-bar .btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll('#event-body tr').forEach(row => {{
    row.style.display = (phase === 'all' || row.dataset.phase === phase) ? '' : 'none';
  }});
}}
</script>
</body>
</html>
"""


def render_report(
    report: RecoveryReport | dict[str, Any],
    *,
    fmt: str = "text",
    no_color: bool = False,
    verbose: bool = False,
) -> str:
    """Dispatch report rendering across text, json, jsonld, markdown, and html."""
    data = _as_dict(report)
    if fmt == "json":
        return json.dumps(data, indent=2, sort_keys=True)
    if fmt == "jsonld":
        return json.dumps(to_jsonld(data), indent=2, sort_keys=True)
    if fmt == "markdown":
        return format_markdown(data)
    if fmt == "html":
        return format_html_dossier(data)
    return format_terminal(data, no_color=no_color, verbose=verbose)
