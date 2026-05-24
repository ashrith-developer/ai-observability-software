from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .models import ServiceMetric, TelemetryPoint


@dataclass
class SimulatorState:
    tick: int = 0
    incident: bool = False
    healed: bool = False


SERVICES = [
    ("API Gateway", 78, "Checkout Service"),
    ("Checkout Service", 142, "Payment Service"),
    ("Payment Service", 118, "PostgreSQL"),
    ("Inventory Service", 91, "Redis Cache"),
    ("Redis Cache", 24, "Inventory Service"),
    ("PostgreSQL", 86, "Payment Service"),
]


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def next_point(state: SimulatorState) -> TelemetryPoint:
    state.tick += 1
    incident_heat = clamp((state.tick % 80) / 34, 0.25, 1) if state.incident and not state.healed else 0
    recovery = 0.22 if state.healed else 1
    wave = math.sin(state.tick * 0.7) * 8 + math.cos(state.tick * 0.23) * 6
    jitter = random.uniform(-3, 3)

    metrics: list[ServiceMetric] = []
    for index, (name, base, dep) in enumerate(SERVICES):
        db_path = name in {"PostgreSQL", "Payment Service", "Checkout Service"}
        pressure = incident_heat * recovery if db_path else incident_heat * 0.28
        latency = round(base + wave + jitter + pressure * (index + 3) * 48)
        error_rate = clamp(0.3 + pressure * (index + 1) * 0.55, 0, 8.8)
        saturation = clamp(28 + pressure * 67 + math.sin(state.tick + index) * 7, 8, 99)
        metrics.append(
            ServiceMetric(
                name=name,
                dependency=dep,
                latency_ms=latency,
                p50_ms=round(latency * 0.45),
                p90_ms=round(latency * 0.72),
                p99_ms=round(latency * 1.08),
                error_rate=error_rate,
                saturation=saturation,
            )
        )

    checkout = next(metric for metric in metrics if metric.name == "Checkout Service")
    postgres = next(metric for metric in metrics if metric.name == "PostgreSQL")
    p99 = max(metric.p99_ms for metric in metrics)
    avg_error = sum(metric.error_rate for metric in metrics) / len(metrics)

    return TelemetryPoint(
        p50_ms=checkout.p50_ms,
        p90_ms=checkout.p90_ms,
        p99_ms=p99,
        error_rate=avg_error,
        db_pool=postgres.saturation,
        cpu=clamp(35 + incident_heat * 54 + math.sin(state.tick * 0.4) * 10, 12, 96),
        queue=clamp(18 + incident_heat * 72 + math.cos(state.tick * 0.35) * 8, 4, 99),
        service_metrics=metrics,
    )
