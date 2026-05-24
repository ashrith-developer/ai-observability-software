# SignalMind Architecture

## Product Loop

SignalMind turns raw telemetry into operational decisions:

1. OpenTelemetry emits metrics, traces, and logs.
2. The OTel Collector routes telemetry to Prometheus, Tempo, and Loki.
3. The AI analysis service reads the active time window.
4. The RCA engine ranks candidate causes.
5. Guardrails evaluate the explanation and remediation request.
6. LangSmith traces the AI workflow for inspection and evals.
7. MCP exposes incident context and safe remediation tools to agents.
8. The dashboard shows the current bottleneck, evidence, and next action.

## RCA Scoring

The current scoring model is deterministic and explainable:

```text
score =
  correlation_strength * 42
  + anomaly_magnitude * 24
  + temporal_lead_score * 18
  + dependency_graph_proximity * 16
```

This gives engineers inspectable evidence before an LLM is introduced. The LLM layer should summarize and reason over evidence, not invent evidence.

## Guardrail Layers

SignalMind uses multiple gates before any remediation is allowed:

- Schema guardrails: invalid telemetry or incident data is rejected.
- Evidence guardrails: summaries need supporting RCA evidence.
- Confidence guardrails: remediation requires at least 85% confidence.
- Severity guardrails: only high or critical incidents are eligible.
- Catalog guardrails: only known actions can be proposed.
- Approval guardrails: restarts and rollbacks require human approval.
- Execution guardrails: this scaffold returns command plans instead of executing them.

## LangSmith Usage

LangSmith should be used for:

- tracing incident analysis calls
- tracing remediation planning calls
- comparing RCA output against expected incident labels
- testing prompt versions before production rollout
- monitoring drift in root-cause explanations

The code uses optional decorators so local development does not require a LangSmith key.

## MCP Usage

The MCP server exposes:

- resources for current incident state and root-cause ranking
- tools for injecting incidents, marking recovery, and proposing remediations

This lets an operator agent ask for current system state without direct database access and propose actions through the same guardrails as the dashboard.

## Production Data Path

Recommended production flow:

```text
Services
  -> OpenTelemetry SDKs
  -> OTel Collector
  -> Prometheus / Tempo / Loki
  -> SignalMind Analysis API
  -> LangSmith traces and evals
  -> Dashboard + MCP tools
  -> Approval workflow
  -> Kubernetes / cloud remediation APIs
```

## What To Replace First

The simulator is now partially replaced by the demo checkout service. Continue in this order:

1. Expand the Prometheus query client from demo metrics to real service metrics.
2. Add trace lookup client for Tempo.
3. Add log pattern client for Loki.
4. Build the dependency graph from spans.
5. Add historical storage for RCA windows.
6. Add LLM narrative layer with evals and guardrails.

## Demo Telemetry Path

```text
traffic.ps1
  -> demo-checkout /checkout
  -> /metrics scraped by Prometheus
  -> SignalMind queries Prometheus
  -> RCA ranking updates in the dashboard
```

The demo service also exports OTLP spans to the Collector when the full Docker stack is running.
