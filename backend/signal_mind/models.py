from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class Severity(str, Enum):
    normal = "Normal"
    elevated = "Elevated"
    high = "High"
    critical = "Critical"


class ServiceMetric(BaseModel):
    name: str
    dependency: str
    latency_ms: int = Field(ge=0)
    p50_ms: int = Field(ge=0)
    p90_ms: int = Field(ge=0)
    p99_ms: int = Field(ge=0)
    error_rate: float = Field(ge=0)
    saturation: float = Field(ge=0, le=100)


class TelemetryPoint(BaseModel):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    p50_ms: int = Field(ge=0)
    p90_ms: int = Field(ge=0)
    p99_ms: int = Field(ge=0)
    error_rate: float = Field(ge=0)
    db_pool: float = Field(ge=0, le=100)
    cpu: float = Field(ge=0, le=100)
    queue: float = Field(ge=0, le=100)
    service_metrics: list[ServiceMetric]


class RootCauseCandidate(BaseModel):
    name: str
    score: int = Field(ge=0, le=100)
    correlation: float = Field(ge=-1, le=1)
    magnitude: float = Field(ge=0, le=1)
    lead: float = Field(ge=0, le=1)
    topology_proximity: float = Field(ge=0, le=1)
    evidence: list[str]


class GuardrailDecision(BaseModel):
    allowed: bool
    mode: Literal["dry_run", "approval_required", "execute"]
    reasons: list[str]
    required_approvals: list[str] = []


class IncidentBrief(BaseModel):
    incident_id: str
    severity: Severity
    confidence: int = Field(ge=0, le=100)
    root_cause: str
    summary: str
    recommended_action: str
    evidence: list[str]
    guardrail: GuardrailDecision


class AnalysisResponse(BaseModel):
    incident: IncidentBrief
    ranking: list[RootCauseCandidate]
    telemetry: TelemetryPoint
    spans: list[dict]
    releases: list[dict]
    source: Literal["simulator", "prometheus"] = "simulator"


class RemediationRequest(BaseModel):
    incident_id: str
    action: Literal[
        "scale_checkout_workers",
        "increase_db_pool",
        "restart_unhealthy_pods",
        "rollback_release",
        "shed_low_priority_traffic",
    ]
    requested_by: str = "operator"
    dry_run: bool = True


class RemediationResult(BaseModel):
    action: str
    status: Literal["blocked", "dry_run", "queued", "executed"]
    guardrail: GuardrailDecision
    commands: list[str]
    notes: list[str]
