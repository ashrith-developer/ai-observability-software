from __future__ import annotations

import math

from .models import RootCauseCandidate, Severity, TelemetryPoint


SIGNALS = {
    "CPU Saturation": 0.76,
    "Request Queue Growth": 0.82,
    "DB Pool Saturation": 0.96,
    "Redis Timeout Rate": 0.42,
    "External Payment API": 0.64,
}


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def correlation(left: list[float], right: list[float]) -> float:
    n = min(len(left), len(right))
    if n < 4:
        return 0
    xs = left[-n:]
    ys = right[-n:]
    avg_x = sum(xs) / n
    avg_y = sum(ys) / n
    numerator = sum((x - avg_x) * (ys[index] - avg_y) for index, x in enumerate(xs))
    denominator_x = math.sqrt(sum((x - avg_x) ** 2 for x in xs))
    denominator_y = math.sqrt(sum((y - avg_y) ** 2 for y in ys))
    if not denominator_x or not denominator_y:
        return 0
    return numerator / (denominator_x * denominator_y)


def earliest_deviation(values: list[float]) -> int:
    if len(values) < 4:
        return len(values)
    baseline = values[: min(8, len(values))]
    avg = sum(baseline) / len(baseline)
    threshold = avg * 1.25
    for index, value in enumerate(values):
        if value > threshold:
            return index
    return len(values)


def rank_root_causes(history: list[TelemetryPoint]) -> list[RootCauseCandidate]:
    p99 = [point.p99_ms for point in history]
    vectors = {
        "CPU Saturation": [point.cpu for point in history],
        "Request Queue Growth": [point.queue for point in history],
        "DB Pool Saturation": [point.db_pool for point in history],
        "Redis Timeout Rate": [
            next(metric for metric in point.service_metrics if metric.name == "Redis Cache").error_rate * 10
            for point in history
        ],
        "External Payment API": [
            next(metric for metric in point.service_metrics if metric.name == "Payment Service").latency_ms
            for point in history
        ],
    }

    candidates: list[RootCauseCandidate] = []
    for name, proximity in SIGNALS.items():
        values = vectors[name]
        corr = max(0, correlation(values, p99))
        magnitude = clamp((values[-1] - values[0]) / 80, 0, 1)
        lead = 1 - earliest_deviation(values) / max(1, len(history))
        score = round(clamp(corr * 42 + magnitude * 24 + lead * 18 + proximity * 16, 0, 100))
        evidence = [
            f"correlation={corr:.2f}",
            f"anomaly_magnitude={magnitude:.2f}",
            f"lead_score={lead:.2f}",
            f"dependency_proximity={proximity:.2f}",
        ]
        candidates.append(
            RootCauseCandidate(
                name=name,
                score=score,
                correlation=corr,
                magnitude=magnitude,
                lead=lead,
                topology_proximity=proximity,
                evidence=evidence,
            )
        )
    return sorted(candidates, key=lambda candidate: candidate.score, reverse=True)


def severity_for(point: TelemetryPoint, confidence: int) -> Severity:
    if point.p99_ms > 700 or point.error_rate > 6:
        return Severity.critical
    if point.p99_ms > 520 or confidence > 84:
        return Severity.high
    if point.p99_ms > 360 or point.error_rate > 2.8:
        return Severity.elevated
    return Severity.normal
