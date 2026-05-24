from __future__ import annotations

from collections import deque
from pathlib import Path
import os

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, Gauge, generate_latest
from starlette.responses import FileResponse, Response

from .analysis import analyze, plan_remediation
from .models import AnalysisResponse, RemediationRequest, RemediationResult
from .prometheus_client import latest_demo_checkout_point
from .simulator import SimulatorState, next_point
from .telemetry import configure_otel

load_dotenv()

app = FastAPI(title="SignalMind AI Observability API", version="0.2.0")
configure_otel(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

state = SimulatorState()
history = deque(maxlen=36)
PROJECT_ROOT = Path(os.getenv("FRONTEND_ROOT", Path(__file__).resolve().parents[2]))
if not (PROJECT_ROOT / "index.html").exists():
    PROJECT_ROOT = Path("/app")
p99_gauge = Gauge("signalmind_checkout_p99_latency_ms", "Current checkout p99 latency in milliseconds")
confidence_gauge = Gauge("signalmind_ai_confidence", "Current AI root-cause confidence")
error_gauge = Gauge("signalmind_error_rate", "Current average service error rate")

for _ in range(12):
    history.append(next_point(state))


def append_best_telemetry_point() -> str:
    prometheus_point = latest_demo_checkout_point()
    if prometheus_point is not None:
        history.append(prometheus_point)
        return "prometheus"
    history.append(next_point(state))
    return "simulator"


def notify_demo_checkout(path: str) -> None:
    demo_url = os.getenv("DEMO_CHECKOUT_URL")
    if not demo_url:
        return
    try:
        httpx.post(f"{demo_url.rstrip('/')}{path}", timeout=1.5)
    except Exception:
        return


def current_analysis(source: str | None = None) -> AnalysisResponse:
    if not history:
        history.append(next_point(state))
    result = analyze(list(history), source=source or "simulator")
    p99_gauge.set(result.telemetry.p99_ms)
    confidence_gauge.set(result.incident.confidence)
    error_gauge.set(result.telemetry.error_rate)
    return result


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "signalmind-api"}


@app.get("/")
def dashboard() -> FileResponse:
    return FileResponse(PROJECT_ROOT / "index.html")


@app.get("/app.js")
def dashboard_js() -> FileResponse:
    return FileResponse(PROJECT_ROOT / "app.js")


@app.get("/styles.css")
def dashboard_css() -> FileResponse:
    return FileResponse(PROJECT_ROOT / "styles.css")


@app.get("/metrics")
def metrics() -> Response:
    current_analysis()
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/analysis", response_model=AnalysisResponse)
def get_analysis() -> AnalysisResponse:
    source = append_best_telemetry_point()
    return current_analysis(source)


@app.post("/api/incidents/inject", response_model=AnalysisResponse)
def inject_incident() -> AnalysisResponse:
    notify_demo_checkout("/admin/incident")
    state.incident = True
    state.healed = False
    state.tick = 0
    history.clear()
    for _ in range(12):
        history.append(next_point(state))
    return current_analysis("simulator")


@app.post("/api/incidents/heal", response_model=AnalysisResponse)
def heal_incident() -> AnalysisResponse:
    notify_demo_checkout("/admin/heal")
    state.healed = True
    source = append_best_telemetry_point()
    return current_analysis(source)


@app.post("/api/remediations", response_model=RemediationResult)
def remediate(request: RemediationRequest) -> RemediationResult:
    return plan_remediation(current_analysis().incident, request)
