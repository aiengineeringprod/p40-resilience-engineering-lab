"""Pure summary functions: nearest-rank percentiles and the run summary. No I/O, no clock."""

import math

from .agent import FixtureTicketAgent
from .stack import RequestRow


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile. Returns 0.0 for an empty sample; never interpolates."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return round(ordered[rank - 1], 2)


def summarize(rows: list[RequestRow], transitions: list[dict], agent: FixtureTicketAgent, faults: int) -> dict:
    total = len(rows)
    counts = {name: 0 for name in ("succeeded", "recovered", "degraded", "failed", "unknown_outcome")}
    for row in rows:
        counts[row.outcome] += 1
    attempts = [attempt for row in rows for attempt in row.attempts]
    latencies = [row.completed_ms - row.arrival_ms for row in rows]
    horizon_ms = max((row.completed_ms for row in rows), default=0.0)
    served = counts["succeeded"] + counts["recovered"]
    commits = agent.commits
    return {
        "total": total,
        **counts,
        "served_rate": round(served / total, 4) if total else 0.0,
        "answered_rate": round((served + counts["degraded"]) / total, 4) if total else 0.0,
        "attempts": len(attempts),
        "retries": sum(1 for attempt in attempts if attempt.backoff_ms is not None),
        "fast_fails": sum(1 for attempt in attempts if attempt.result == "circuit_open"),
        "bulkhead_rejections": sum(1 for attempt in attempts if attempt.result == "bulkhead_full"),
        "breaker_opens": sum(1 for item in transitions if item["to_state"] == "open"),
        "latency_p50_ms": percentile(latencies, 50),
        "latency_p95_ms": percentile(latencies, 95),
        "latency_p99_ms": percentile(latencies, 99),
        "throughput_rps": round(total / (horizon_ms / 1000), 2) if horizon_ms > 0 else 0.0,
        "side_effect_commits": commits,
        "duplicate_commits": max(0, commits - len(agent.tickets)),
        "faults_injected": faults,
    }
