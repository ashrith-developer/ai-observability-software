from __future__ import annotations

import os
import random
import time
from contextlib import contextmanager
from dataclasses import dataclass

from fastapi import FastAPI
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.responses import Response


@dataclass
class IncidentState:
    enabled: bool = False
    db_pool_pressure: float = 28
    queue_depth: float = 12
    cpu_pressure: float = 34


state = IncidentState()
app = FastAPI(title="Demo Checkout Service", version="0.1.0")

request_latency = Histogram(
    "demo_checkout_request_duration_seconds",
    "Checkout request duration in seconds.",
    ["endpoint", "status"],
    buckets=(0.025, 0.05, 0.075, 0.1, 0.15, 0.25, 0.4, 0.65, 1, 1.5, 2.5),
)
request_count = Counter("demo_checkout_requests_total", "Checkout request count.", ["endpoint", "status"])
error_count = Counter("demo_checkout_errors_total", "Checkout error count.", ["endpoint"])
db_pool_gauge = Gauge("demo_checkout_db_pool_usage_percent", "Payment DB pool usage percent.")
queue_gauge = Gauge("demo_checkout_queue_usage_percent", "Checkout request queue usage percent.")
cpu_gauge = Gauge("demo_checkout_cpu_usage_percent", "Checkout CPU usage percent.")


def configure_otel() -> None:
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except Exception:
        return

    provider = TracerProvider(resource=Resource.create({"service.name": "demo-checkout"}))
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if endpoint:
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True)))
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app)


configure_otel()


@contextmanager
def span(name: str):
    try:
        from opentelemetry import trace

        tracer = trace.get_tracer("demo-checkout")
        with tracer.start_as_current_span(name):
            yield
    except Exception:
        yield


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def update_pressure() -> None:
    if state.enabled:
        state.db_pool_pressure = clamp(state.db_pool_pressure + random.uniform(3, 8), 45, 98)
        state.queue_depth = clamp(state.queue_depth + random.uniform(2, 7), 25, 95)
        state.cpu_pressure = clamp(state.cpu_pressure + random.uniform(1, 5), 35, 88)
    else:
        state.db_pool_pressure = clamp(state.db_pool_pressure - random.uniform(3, 7), 18, 42)
        state.queue_depth = clamp(state.queue_depth - random.uniform(2, 6), 8, 34)
        state.cpu_pressure = clamp(state.cpu_pressure - random.uniform(1, 4), 24, 48)

    db_pool_gauge.set(state.db_pool_pressure)
    queue_gauge.set(state.queue_depth)
    cpu_gauge.set(state.cpu_pressure)


def simulated_checkout_latency() -> float:
    base = random.uniform(0.055, 0.11)
    if state.enabled:
        db_wait = state.db_pool_pressure / 100 * random.uniform(0.45, 0.85)
        queue_wait = state.queue_depth / 100 * random.uniform(0.12, 0.28)
        return base + db_wait + queue_wait
    return base + random.uniform(0.01, 0.04)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "demo-checkout", "incident": state.enabled}


@app.post("/admin/incident")
def inject_incident() -> dict:
    state.enabled = True
    return {"incident": state.enabled, "message": "DB pool pressure incident enabled"}


@app.post("/admin/heal")
def heal() -> dict:
    state.enabled = False
    return {"incident": state.enabled, "message": "Recovery mode enabled"}


@app.get("/checkout")
def checkout() -> dict:
    update_pressure()
    latency = simulated_checkout_latency()
    status = "error" if state.enabled and random.random() < 0.12 else "ok"

    with span("checkout"):
        with span("payment.authorize"):
            time.sleep(min(latency * 0.32, 0.28))
        with span("inventory.reserve"):
            time.sleep(min(latency * 0.16, 0.12))
        with span("postgres.checkout_query"):
            time.sleep(min(latency * 0.42, 0.55))

    request_latency.labels(endpoint="/checkout", status=status).observe(latency)
    request_count.labels(endpoint="/checkout", status=status).inc()
    if status == "error":
        error_count.labels(endpoint="/checkout").inc()

    return {
        "status": status,
        "latency_ms": round(latency * 1000),
        "db_pool": round(state.db_pool_pressure, 1),
        "queue": round(state.queue_depth, 1),
        "cpu": round(state.cpu_pressure, 1),
    }


@app.get("/metrics")
def metrics() -> Response:
    update_pressure()
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
