from __future__ import annotations

from .guardrails import evaluate_ai_output, evaluate_remediation
from .langsmith_hooks import traced
from .models import AnalysisResponse, IncidentBrief, RemediationRequest, RemediationResult, TelemetryPoint
from .rca import rank_root_causes, severity_for


def build_spans(point: TelemetryPoint) -> list[dict]:
    by_name = {metric.name: metric for metric in point.service_metrics}
    return [
        {"name": "API Gateway", "start": 0, "duration_ms": by_name["API Gateway"].latency_ms},
        {"name": "Checkout", "start": 12, "duration_ms": by_name["Checkout Service"].latency_ms},
        {"name": "Payment", "start": 30, "duration_ms": by_name["Payment Service"].latency_ms},
        {"name": "Inventory", "start": 30, "duration_ms": by_name["Inventory Service"].latency_ms},
        {"name": "PostgreSQL", "start": 58, "duration_ms": by_name["PostgreSQL"].latency_ms},
        {"name": "Redis", "start": 58, "duration_ms": by_name["Redis Cache"].latency_ms},
    ]


def build_releases(point: TelemetryPoint) -> list[dict]:
    hot = point.p99_ms > 360
    return [
        {"version": "v1.3.8", "service": "Payment Service", "note": "Rollout completed 7 minutes before anomaly.", "delta": "+42%" if hot else "+3%"},
        {"version": "v1.3.7", "service": "Checkout Service", "note": "Cache warmup adjustment.", "delta": "+5%"},
        {"version": "v1.3.6", "service": "Inventory Service", "note": "Read replica routing.", "delta": "-8%"},
    ]


def recommended_action(root_cause: str) -> str:
    if root_cause == "DB Pool Saturation":
        return "Increase DB pool in dry-run first, shed low-priority checkout work, and inspect slow SQL."
    if root_cause == "CPU Saturation":
        return "Scale checkout workers and inspect the latest release for CPU regression."
    if root_cause == "Request Queue Growth":
        return "Scale checkout workers and enable queue backpressure for non-critical traffic."
    return "Open related traces and keep remediation gated until evidence improves."


@traced("signalmind.analyze_incident")
def analyze(history: list[TelemetryPoint], source: str = "simulator") -> AnalysisResponse:
    point = history[-1]
    ranking = rank_root_causes(history)
    top = ranking[0]
    severity = severity_for(point, top.score)
    summary = (
        f"{top.name} is the leading hypothesis with {top.score}% confidence. "
        "The signal moved with p99 latency inside the current sliding window, "
        "deviated early, and is close to the checkout dependency path."
    )
    guardrail = evaluate_ai_output(summary, top.evidence)
    incident = IncidentBrief(
        incident_id="INC-2026-092" if severity.value in {"High", "Critical"} else "INC-2026-001",
        severity=severity,
        confidence=top.score,
        root_cause=top.name,
        summary=summary,
        recommended_action=recommended_action(top.name),
        evidence=top.evidence,
        guardrail=guardrail,
    )
    return AnalysisResponse(
        incident=incident,
        ranking=ranking,
        telemetry=point,
        spans=build_spans(point),
        releases=build_releases(point),
        source=source,  # type: ignore[arg-type]
    )


@traced("signalmind.remediation_plan")
def plan_remediation(incident: IncidentBrief, request: RemediationRequest) -> RemediationResult:
    guardrail = evaluate_remediation(incident, request)
    command_catalog = {
        "scale_checkout_workers": ["kubectl scale deploy/checkout --replicas=8"],
        "increase_db_pool": ["kubectl set env deploy/payment DB_POOL_SIZE=100"],
        "restart_unhealthy_pods": ["kubectl rollout restart deploy/checkout"],
        "rollback_release": ["kubectl rollout undo deploy/payment"],
        "shed_low_priority_traffic": ["kubectl apply -f policies/checkout-load-shed.yaml"],
    }
    commands = command_catalog.get(request.action, [])
    if not guardrail.allowed:
        status = "blocked"
    elif request.dry_run:
        status = "dry_run"
    elif guardrail.mode == "execute":
        status = "queued"
    else:
        status = "blocked"

    return RemediationResult(
        action=request.action,
        status=status,
        guardrail=guardrail,
        commands=commands,
        notes=[
            "Commands are returned as a plan in this scaffold.",
            "Wire execution to your deployment platform only after approvals and audit logging are enforced.",
        ],
    )
