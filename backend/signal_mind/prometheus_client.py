from __future__ import annotations

import os
import math
from datetime import datetime, timezone

import httpx

from .models import ServiceMetric, TelemetryPoint


class PrometheusUnavailable(Exception):
    pass


def _prometheus_url() -> str | None:
    return os.getenv("PROMETHEUS_URL")


def _query(base_url: str, expr: str) -> float:
    response = httpx.get(f"{base_url.rstrip('/')}/api/v1/query", params={"query": expr}, timeout=2.5)
    response.raise_for_status()
    payload = response.json()
    if payload.get("status") != "success":
        raise PrometheusUnavailable(f"Prometheus query failed: {expr}")
    result = payload.get("data", {}).get("result", [])
    if not result:
        raise PrometheusUnavailable(f"Prometheus returned no data for: {expr}")
    return float(result[0]["value"][1])


def _query_optional(base_url: str, expr: str, default: float = 0) -> float:
    try:
        return _query(base_url, expr)
    except Exception:
        return default


def _finite(value: float) -> bool:
    return math.isfinite(value) and value >= 0


def latest_demo_checkout_point() -> TelemetryPoint | None:
    base_url = _prometheus_url()
    if not base_url:
        return None

    try:
        p50 = _query(
            base_url,
            "histogram_quantile(0.50, sum(rate(demo_checkout_request_duration_seconds_bucket[5m])) by (le))",
        )
        p90 = _query(
            base_url,
            "histogram_quantile(0.90, sum(rate(demo_checkout_request_duration_seconds_bucket[5m])) by (le))",
        )
        p99 = _query(
            base_url,
            "histogram_quantile(0.99, sum(rate(demo_checkout_request_duration_seconds_bucket[5m])) by (le))",
        )
        request_rate = _query(
            base_url,
            "sum(rate(demo_checkout_requests_total[5m]))",
        )
        error_rate = _query_optional(
            base_url,
            "sum(rate(demo_checkout_errors_total[5m]))",
            0,
        )
        db_pool = _query(base_url, "demo_checkout_db_pool_usage_percent")
        queue = _query(base_url, "demo_checkout_queue_usage_percent")
        cpu = _query(base_url, "demo_checkout_cpu_usage_percent")
    except Exception:
        return None

    if not all(_finite(value) for value in [p50, p90, p99]):
        avg_latency = _query_optional(
            base_url,
            "sum(rate(demo_checkout_request_duration_seconds_sum[5m])) / sum(rate(demo_checkout_request_duration_seconds_count[5m]))",
            0.12,
        )
        if not _finite(avg_latency):
            avg_latency = 0.12
        p50 = avg_latency * 0.72
        p90 = avg_latency * 1.45
        p99 = avg_latency * 2.15

    error_percent = (error_rate / request_rate * 100) if request_rate > 0 else 0
    p50_ms = round(p50 * 1000)
    p90_ms = round(p90 * 1000)
    p99_ms = round(p99 * 1000)
    checkout_latency = max(p90_ms, 1)
    postgres_latency = round(checkout_latency * (0.45 + db_pool / 260))
    payment_latency = round(checkout_latency * 0.62)
    gateway_latency = round(checkout_latency * 0.32)
    inventory_latency = round(checkout_latency * 0.24)
    redis_latency = round(max(18, checkout_latency * 0.08))

    services = [
        ServiceMetric(
            name="API Gateway",
            dependency="Checkout Service",
            latency_ms=gateway_latency,
            p50_ms=round(gateway_latency * 0.45),
            p90_ms=round(gateway_latency * 0.72),
            p99_ms=round(gateway_latency * 1.08),
            error_rate=error_percent * 0.25,
            saturation=max(12, queue * 0.35),
        ),
        ServiceMetric(
            name="Checkout Service",
            dependency="Payment Service",
            latency_ms=checkout_latency,
            p50_ms=p50_ms,
            p90_ms=p90_ms,
            p99_ms=p99_ms,
            error_rate=error_percent,
            saturation=queue,
        ),
        ServiceMetric(
            name="Payment Service",
            dependency="PostgreSQL",
            latency_ms=payment_latency,
            p50_ms=round(payment_latency * 0.45),
            p90_ms=round(payment_latency * 0.72),
            p99_ms=round(payment_latency * 1.08),
            error_rate=error_percent * 0.75,
            saturation=max(cpu, db_pool * 0.55),
        ),
        ServiceMetric(
            name="Inventory Service",
            dependency="Redis Cache",
            latency_ms=inventory_latency,
            p50_ms=round(inventory_latency * 0.45),
            p90_ms=round(inventory_latency * 0.72),
            p99_ms=round(inventory_latency * 1.08),
            error_rate=error_percent * 0.15,
            saturation=max(16, cpu * 0.35),
        ),
        ServiceMetric(
            name="Redis Cache",
            dependency="Inventory Service",
            latency_ms=redis_latency,
            p50_ms=round(redis_latency * 0.45),
            p90_ms=round(redis_latency * 0.72),
            p99_ms=round(redis_latency * 1.08),
            error_rate=0,
            saturation=max(10, queue * 0.18),
        ),
        ServiceMetric(
            name="PostgreSQL",
            dependency="Payment Service",
            latency_ms=postgres_latency,
            p50_ms=round(postgres_latency * 0.45),
            p90_ms=round(postgres_latency * 0.72),
            p99_ms=round(postgres_latency * 1.08),
            error_rate=error_percent * 0.4,
            saturation=db_pool,
        ),
    ]

    return TelemetryPoint(
        timestamp=datetime.now(timezone.utc),
        p50_ms=p50_ms,
        p90_ms=p90_ms,
        p99_ms=p99_ms,
        error_rate=error_percent,
        db_pool=db_pool,
        cpu=cpu,
        queue=queue,
        service_metrics=services,
    )
