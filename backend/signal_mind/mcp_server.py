from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from .analysis import plan_remediation
from .main import current_analysis, heal_incident, inject_incident
from .models import RemediationRequest

mcp = FastMCP("SignalMind Observability")


@mcp.resource("signalmind://incident/current")
def current_incident() -> str:
    """Return the current incident brief as JSON."""
    return current_analysis().incident.model_dump_json(indent=2)


@mcp.resource("signalmind://root-cause/ranking")
def current_ranking() -> str:
    """Return current root-cause ranking as JSON."""
    return current_analysis().model_dump_json(indent=2)


@mcp.tool()
def inject_checkout_incident() -> str:
    """Inject a checkout latency incident in the simulator."""
    return inject_incident().incident.model_dump_json(indent=2)


@mcp.tool()
def mark_incident_healed() -> str:
    """Move the simulator into recovery mode."""
    return heal_incident().incident.model_dump_json(indent=2)


@mcp.tool()
def propose_remediation(action: str, dry_run: bool = True, requested_by: str = "mcp-client") -> str:
    """Create a guarded remediation plan for the current incident."""
    analysis = current_analysis()
    request = RemediationRequest(
        incident_id=analysis.incident.incident_id,
        action=action,  # type: ignore[arg-type]
        dry_run=dry_run,
        requested_by=requested_by,
    )
    return plan_remediation(analysis.incident, request).model_dump_json(indent=2)


if __name__ == "__main__":
    mcp.run()
