# SignalMind Observability Platform

SignalMind is an AI-driven observability platform scaffold for OpenTelemetry systems. It combines a product dashboard, a FastAPI analysis service, LangSmith tracing hooks, guardrail-gated remediation, MCP tools, and an OpenTelemetry/Grafana stack.

## What You Have Now

- Browser dashboard with live service health, latency trends, root-cause ranking, span waterfall, deployment impact, and AI incident brief.
- Backend API in `backend/signal_mind` with typed telemetry models, RCA scoring, remediation policy checks, and Prometheus metrics.
- LangSmith-ready tracing wrapper for incident analysis and remediation planning.
- MCP server exposing current incident context and guarded remediation tools.
- Docker Compose stack for API, OpenTelemetry Collector, Prometheus, Tempo, Loki, and Grafana.
- Instrumented demo checkout service that emits Prometheus metrics and OpenTelemetry traces.
- Local simulator fallback, so the dashboard still works even before the backend is running.

## Run The Frontend Only

Open `index.html` in a browser.

The frontend tries `http://localhost:8000` first. If the backend is offline, it falls back to the browser simulator.

## Run The Backend Locally

Install Python 3.12, then:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn signal_mind.main:app --reload --host 0.0.0.0 --port 8000
```

API:

- `GET /health`
- `GET /api/analysis`
- `POST /api/incidents/inject`
- `POST /api/incidents/heal`
- `POST /api/remediations`
- `GET /metrics`

## Enable LangSmith

Set these in `backend/.env` or your shell:

```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_langsmith_key
LANGSMITH_PROJECT=signalmind-observability
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
```

The decorated paths are:

- `signalmind.analyze_incident`
- `signalmind.remediation_plan`

These traces let you inspect RCA inputs, outputs, guardrail decisions, and remediation plans in LangSmith.

## Run The Full Observability Stack

```powershell
docker-compose up -d --build
```

Services:

- Dashboard: open `index.html`
- API: `http://localhost:8000`
- Demo checkout service: `http://localhost:8080`
- Grafana: `http://localhost:3000`
- Prometheus: `http://localhost:9090`
- Tempo: `http://localhost:3200`
- Loki: `http://localhost:3100`
- OTLP ingest: `localhost:4317` and `localhost:4318`

## Generate Real Demo Telemetry

With Docker running, start traffic against the demo checkout service:

```powershell
.\services\demo_checkout\traffic.ps1
```

Then open:

```text
http://localhost:8000/
```

The badge near the dashboard buttons tells you which data source is active:

- `Prometheus data`: SignalMind is analyzing metrics scraped from the demo checkout service.
- `API simulator`: the backend is alive, but Prometheus does not have usable demo metrics yet.
- `Simulator mode`: the browser could not reach the backend.

You can also control the demo service directly:

```powershell
Invoke-WebRequest -UseBasicParsing -Method POST http://localhost:8080/admin/incident
Invoke-WebRequest -UseBasicParsing -Method POST http://localhost:8080/admin/heal
Invoke-WebRequest -UseBasicParsing http://localhost:8080/checkout
```

When you click **Inject Incident** in the SignalMind dashboard, the backend also calls the demo service incident endpoint if `DEMO_CHECKOUT_URL` is configured.

## Run The MCP Server

After installing backend dependencies:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m signal_mind.mcp_server
```

MCP resources:

- `signalmind://incident/current`
- `signalmind://root-cause/ranking`

MCP tools:

- `inject_checkout_incident`
- `mark_incident_healed`
- `propose_remediation`

## Guardrails Included

- Pydantic schema validation for telemetry, incidents, RCA candidates, and remediation results.
- Evidence requirement for AI incident summaries.
- Output length guardrail for incident command usability.
- Confidence threshold: remediation requires at least 85%.
- Severity threshold: only high or critical incidents can auto-remediate.
- Approved action catalog.
- High-risk action approval gates for rollback and restarts.
- Dry-run default for all remediation plans.
- Command generation is separated from execution.

## Production Next Steps

1. Replace demo metrics with customer service metrics from Prometheus.
2. Add Tempo trace lookup for the exact slow checkout trace.
3. Add Loki log pattern retrieval for each incident window.
4. Add ClickHouse or TimescaleDB for historical telemetry windows.
5. Add a queue such as Kafka or Redpanda for telemetry events.
6. Add an LLM provider behind the analysis layer for narrative explanations.
7. Add LangSmith eval datasets for RCA quality, hallucination checks, and remediation safety.
8. Add Kubernetes RBAC and an approval workflow before command execution.
9. Add tenant isolation, auth, audit logs, and encrypted secret storage.

## Key Files

- `index.html`, `styles.css`, `app.js`: dashboard
- `backend/signal_mind/main.py`: API
- `backend/signal_mind/analysis.py`: AI analysis and remediation planning
- `backend/signal_mind/guardrails.py`: policy checks
- `backend/signal_mind/mcp_server.py`: MCP resources and tools
- `backend/signal_mind/prometheus_client.py`: Prometheus telemetry reader
- `services/demo_checkout/app.py`: instrumented checkout demo service
- `observability/otel-collector.yaml`: OTel pipelines
- `docker-compose.yml`: full local platform
