from __future__ import annotations

from .models import GuardrailDecision, IncidentBrief, RemediationRequest, Severity


HIGH_RISK_ACTIONS = {"rollback_release", "restart_unhealthy_pods"}
WRITE_ACTIONS = {
    "scale_checkout_workers",
    "increase_db_pool",
    "restart_unhealthy_pods",
    "rollback_release",
    "shed_low_priority_traffic",
}


def evaluate_ai_output(summary: str, evidence: list[str]) -> GuardrailDecision:
    reasons: list[str] = []
    if not summary.strip():
        reasons.append("AI summary is empty.")
    if len(summary) > 900:
        reasons.append("AI summary is too long for incident command use.")
    if not evidence:
        reasons.append("No supporting telemetry evidence was attached.")

    return GuardrailDecision(
        allowed=not reasons,
        mode="dry_run" if not reasons else "approval_required",
        reasons=reasons or ["Output passed schema, length, and evidence checks."],
    )


def evaluate_remediation(incident: IncidentBrief, request: RemediationRequest) -> GuardrailDecision:
    reasons: list[str] = []
    approvals: list[str] = []

    if request.action not in WRITE_ACTIONS:
        reasons.append("Action is not in the approved remediation catalog.")
    if incident.severity not in {Severity.high, Severity.critical}:
        reasons.append("Incident severity is below auto-remediation threshold.")
    if incident.confidence < 85:
        reasons.append("RCA confidence is below 85%.")
    if request.action in HIGH_RISK_ACTIONS:
        approvals.append("SRE lead")
        approvals.append("service owner")
    if not incident.guardrail.allowed:
        reasons.append("Incident brief failed output guardrails.")

    if request.dry_run:
        mode = "dry_run"
        allowed = not reasons
    elif approvals:
        mode = "approval_required"
        allowed = False
    else:
        mode = "execute"
        allowed = not reasons

    return GuardrailDecision(
        allowed=allowed,
        mode=mode,
        reasons=reasons or ["Policy checks passed."],
        required_approvals=approvals,
    )
