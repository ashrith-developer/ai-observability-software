const services = [
  { name: "API Gateway", base: 78, dep: "Checkout Service" },
  { name: "Checkout Service", base: 142, dep: "Payment Service" },
  { name: "Payment Service", base: 118, dep: "PostgreSQL" },
  { name: "Inventory Service", base: 91, dep: "Redis Cache" },
  { name: "Redis Cache", base: 24, dep: "Inventory Service" },
  { name: "PostgreSQL", base: 86, dep: "Payment Service" }
];

const signals = [
  { name: "CPU Saturation", proximity: 0.76 },
  { name: "Request Queue Growth", proximity: 0.82 },
  { name: "DB Pool Saturation", proximity: 0.96 },
  { name: "Redis Timeout Rate", proximity: 0.42 },
  { name: "External Payment API", proximity: 0.64 }
];

const API_BASE = window.location.protocol.startsWith("http") ? window.location.origin : "http://localhost:8000";
let incident = false;
let healed = false;
let tick = 0;
let history = [];

const $ = (id) => document.getElementById(id);

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function sampleTelemetry() {
  tick += 1;
  const incidentHeat = incident && !healed ? clamp((tick % 80) / 34, 0.25, 1) : 0;
  const recovery = healed ? 0.22 : 1;
  const random = Math.sin(tick * 0.7) * 8 + Math.cos(tick * 0.23) * 6;

  const serviceMetrics = services.map((service, index) => {
    const dbImpact = service.name === "PostgreSQL" || service.name === "Payment Service" || service.name === "Checkout Service";
    const pressure = dbImpact ? incidentHeat * recovery : incidentHeat * 0.28;
    const latency = Math.round(service.base + random + pressure * (index + 3) * 48);
    const errorRate = clamp(0.3 + pressure * (index + 1) * 0.55, 0, 8.8);
    const saturation = clamp(28 + pressure * 67 + Math.sin(tick + index) * 7, 8, 99);

    return {
      ...service,
      latency,
      p50: Math.round(latency * 0.45),
      p90: Math.round(latency * 0.72),
      p99: Math.round(latency * 1.08),
      errorRate,
      saturation
    };
  });

  const checkout = serviceMetrics.find((service) => service.name === "Checkout Service");
  const postgres = serviceMetrics.find((service) => service.name === "PostgreSQL");
  const p99 = Math.round(Math.max(...serviceMetrics.map((service) => service.p99)));
  const errorRate = serviceMetrics.reduce((sum, service) => sum + service.errorRate, 0) / serviceMetrics.length;

  const point = {
    time: Date.now(),
    p50: checkout.p50,
    p90: checkout.p90,
    p99,
    errorRate,
    dbPool: postgres.saturation,
    cpu: clamp(35 + incidentHeat * 54 + Math.sin(tick * 0.4) * 10, 12, 96),
    queue: clamp(18 + incidentHeat * 72 + Math.cos(tick * 0.35) * 8, 4, 99),
    serviceMetrics
  };

  history.push(point);
  history = history.slice(-36);
  return point;
}

function correlation(a, b) {
  const n = Math.min(a.length, b.length);
  if (n < 4) return 0;
  const xs = a.slice(-n);
  const ys = b.slice(-n);
  const avgX = xs.reduce((sum, value) => sum + value, 0) / n;
  const avgY = ys.reduce((sum, value) => sum + value, 0) / n;
  const numerator = xs.reduce((sum, value, index) => sum + (value - avgX) * (ys[index] - avgY), 0);
  const denominatorX = Math.sqrt(xs.reduce((sum, value) => sum + (value - avgX) ** 2, 0));
  const denominatorY = Math.sqrt(ys.reduce((sum, value) => sum + (value - avgY) ** 2, 0));
  return denominatorX && denominatorY ? numerator / (denominatorX * denominatorY) : 0;
}

function earliestDeviation(values) {
  const baseline = values.slice(0, 8);
  const avg = baseline.reduce((sum, value) => sum + value, 0) / Math.max(1, baseline.length);
  const threshold = avg * 1.25;
  const index = values.findIndex((value) => value > threshold);
  return index === -1 ? values.length : index;
}

function analyzeRootCause() {
  const p99 = history.map((point) => point.p99);
  const vectors = {
    "CPU Saturation": history.map((point) => point.cpu),
    "Request Queue Growth": history.map((point) => point.queue),
    "DB Pool Saturation": history.map((point) => point.dbPool),
    "Redis Timeout Rate": history.map((point) => point.serviceMetrics.find((service) => service.name === "Redis Cache").errorRate * 10),
    "External Payment API": history.map((point) => point.serviceMetrics.find((service) => service.name === "Payment Service").latency)
  };

  return signals
    .map((signal) => {
      const values = vectors[signal.name];
      const corr = Math.max(0, correlation(values, p99));
      const magnitude = clamp((values.at(-1) - values[0]) / 80, 0, 1);
      const lead = 1 - earliestDeviation(values) / Math.max(1, history.length);
      const score = clamp(corr * 42 + magnitude * 24 + lead * 18 + signal.proximity * 16, 0, 100);
      return { ...signal, corr, magnitude, lead, score: Math.round(score) };
    })
    .sort((a, b) => b.score - a.score);
}

function severityFor(point, confidence) {
  if (point.p99 > 520 || confidence > 84) return "High";
  if (point.p99 > 360 || point.errorRate > 2.8) return "Elevated";
  return "Normal";
}

function renderServices(point) {
  $("serviceGrid").innerHTML = point.serviceMetrics
    .map((service) => {
      const hot = service.p99 > 360;
      const status = hot ? "critical" : service.p99 > 230 ? "warn" : "";
      const label = hot ? "Hot" : service.p99 > 230 ? "Watch" : "OK";
      return `
        <article class="service-card ${hot ? "hot" : ""}">
          <div class="service-top">
            <strong>${service.name}</strong>
            <span class="pill ${status}">${label}</span>
          </div>
          <div class="metric-row"><span>p99 latency</span><strong>${service.p99} ms</strong></div>
          <div class="metric-row"><span>Error rate</span><strong>${service.errorRate.toFixed(1)}%</strong></div>
          <div class="metric-row"><span>Saturation</span><strong>${Math.round(service.saturation)}%</strong></div>
          <div class="metric-row"><span>Dependency</span><strong>${service.dep}</strong></div>
        </article>
      `;
    })
    .join("");
}

function renderChart() {
  const canvas = $("latencyChart");
  const ctx = canvas.getContext("2d");
  const width = canvas.width;
  const height = canvas.height;
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "#fbfdfb";
  ctx.fillRect(0, 0, width, height);
  ctx.strokeStyle = "#d9e2dc";
  ctx.lineWidth = 1;

  for (let i = 0; i < 5; i += 1) {
    const y = 24 + i * 64;
    ctx.beginPath();
    ctx.moveTo(40, y);
    ctx.lineTo(width - 20, y);
    ctx.stroke();
  }

  const max = Math.max(620, ...history.map((point) => point.p99));
  const drawLine = (key, color) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.beginPath();
    history.forEach((point, index) => {
      const x = 42 + (index / Math.max(1, history.length - 1)) * (width - 72);
      const y = height - 34 - (point[key] / max) * (height - 64);
      if (index === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  };

  drawLine("p50", "#2f8f5b");
  drawLine("p90", "#3867b7");
  drawLine("p99", "#c83f49");
  ctx.fillStyle = "#16201d";
  ctx.font = "14px system-ui";
  ctx.fillText("p50", 52, 28);
  ctx.fillText("p90", 96, 28);
  ctx.fillText("p99", 142, 28);
}

function renderRanking(ranking) {
  $("ranking").innerHTML = ranking
    .map((item, index) => `
      <article class="rank-row">
        <strong>#${index + 1}</strong>
        <div>
          <strong>${item.name}</strong>
          <div class="scorebar"><span style="width:${item.score}%"></span></div>
          <p>Correlation ${item.corr.toFixed(2)} - lead ${Math.round(item.lead * 100)}% - topology ${Math.round(item.proximity * 100)}%</p>
        </div>
        <strong>${item.score}%</strong>
      </article>
    `)
    .join("");
}

function renderWaterfall(point) {
  const spans = [
    ["API Gateway", 0, point.serviceMetrics[0].latency],
    ["Checkout", 12, point.serviceMetrics[1].latency],
    ["Payment", 30, point.serviceMetrics[2].latency],
    ["Inventory", 30, point.serviceMetrics[3].latency],
    ["PostgreSQL", 58, point.serviceMetrics[5].latency],
    ["Redis", 58, point.serviceMetrics[4].latency]
  ];
  const max = Math.max(...spans.map((span) => span[2]));
  $("waterfall").innerHTML = spans
    .map(([name, start, duration]) => `
      <div class="span-row">
        <strong>${name}</strong>
        <div class="span-track">
          <div class="span-bar ${duration > 210 ? "slow" : ""}" style="margin-left:${start}%;width:${Math.max(5, (duration / max) * 82)}%"></div>
        </div>
        <span>${duration} ms</span>
      </div>
    `)
    .join("");
}

function renderReleases(point) {
  const latencyDelta = incident && !healed ? "+42%" : "+3%";
  const errorDelta = incident && !healed ? "+3.1x" : "+0.2x";
  $("releaseGrid").innerHTML = `
    <article class="release"><strong>v1.3.8</strong><span>Payment service rollout completed 7 minutes before anomaly.</span><span>${latencyDelta}</span></article>
    <article class="release"><strong>v1.3.7</strong><span>Checkout service cache warmup adjustment.</span><span>+5%</span></article>
    <article class="release"><strong>v1.3.6</strong><span>Inventory service read replica routing.</span><span>-8%</span></article>
    <article class="release"><strong>Errors</strong><span>Current release impact against trailing baseline.</span><span>${errorDelta}</span></article>
  `;
}

function renderAI(point, ranking) {
  const top = ranking[0];
  const confidence = top.score;
  const severity = severityFor(point, confidence);
  $("severity").textContent = severity;
  $("p99").textContent = `${point.p99} ms`;
  $("errors").textContent = `${point.errorRate.toFixed(1)}%`;
  $("confidence").textContent = `${confidence}%`;
  $("incidentId").textContent = incident ? "INC-2026-092" : "INC-2026-001";
  $("guardrail").textContent = confidence > 85 && severity === "High" ? "Auto-heal allowed" : "Human review required";

  const action = top.name === "DB Pool Saturation"
    ? "Increase connection pool, shed low-priority checkout work, and inspect slow SQL."
    : top.name === "CPU Saturation"
      ? "Scale checkout workers and inspect release-level CPU regression."
      : "Open related traces and keep remediation gated.";

  $("aiSummary").innerHTML = `
    <div><strong>Most likely root cause</strong><p>${top.name} with ${confidence}% confidence.</p></div>
    <div><strong>Why it was ranked first</strong><p>It moved with p99 latency inside the active window, deviated early, and sits close to the checkout dependency path.</p></div>
    <div><strong>Recommended action</strong><p>${action}</p></div>
  `;
}

function renderGraph(ranking) {
  const hot = ranking[0]?.name || "";
  const nodes = ["Users", "API Gateway", "Checkout Service", "Payment Service", "PostgreSQL", "Redis Cache", "Inventory Service"];
  $("dependencyGraph").innerHTML = nodes
    .map((node) => {
      const active = (hot.includes("DB") && node === "PostgreSQL") || (hot.includes("Queue") && node === "Checkout Service");
      return `<div class="node ${active ? "active" : ""}">${node}</div>`;
    })
    .join("");
}

function normalizeAnalysis(payload) {
  const telemetry = payload.telemetry;
  const point = {
    time: new Date(telemetry.timestamp).getTime(),
    p50: telemetry.p50_ms,
    p90: telemetry.p90_ms,
    p99: telemetry.p99_ms,
    errorRate: telemetry.error_rate,
    dbPool: telemetry.db_pool,
    cpu: telemetry.cpu,
    queue: telemetry.queue,
    serviceMetrics: telemetry.service_metrics.map((service) => ({
      name: service.name,
      dep: service.dependency,
      latency: service.latency_ms,
      p50: service.p50_ms,
      p90: service.p90_ms,
      p99: service.p99_ms,
      errorRate: service.error_rate,
      saturation: service.saturation
    }))
  };

  const ranking = payload.ranking.map((item) => ({
    name: item.name,
    score: item.score,
    corr: item.correlation,
    magnitude: item.magnitude,
    lead: item.lead,
    proximity: item.topology_proximity
  }));

  return { point, ranking, incident: payload.incident, spans: payload.spans, releases: payload.releases, source: payload.source };
}

async function fetchAnalysis(path = "/api/analysis", options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options
  });
  if (!response.ok) throw new Error(`API request failed: ${response.status}`);
  return normalizeAnalysis(await response.json());
}

function renderBackendWaterfall(spans) {
  const max = Math.max(...spans.map((span) => span.duration_ms));
  $("waterfall").innerHTML = spans
    .map((span) => `
      <div class="span-row">
        <strong>${span.name}</strong>
        <div class="span-track">
          <div class="span-bar ${span.duration_ms > 210 ? "slow" : ""}" style="margin-left:${span.start}%;width:${Math.max(5, (span.duration_ms / max) * 82)}%"></div>
        </div>
        <span>${span.duration_ms} ms</span>
      </div>
    `)
    .join("");
}

function renderBackendReleases(releases) {
  $("releaseGrid").innerHTML = releases
    .map((release) => `
      <article class="release">
        <strong>${release.version}</strong>
        <span>${release.service}: ${release.note}</span>
        <span>${release.delta}</span>
      </article>
    `)
    .join("");
}

function renderBackendAI(incidentBrief) {
  $("severity").textContent = incidentBrief.severity;
  $("confidence").textContent = `${incidentBrief.confidence}%`;
  $("incidentId").textContent = incidentBrief.incident_id;
  $("guardrail").textContent = incidentBrief.guardrail.mode.replace("_", " ");
  $("aiSummary").innerHTML = `
    <div><strong>Most likely root cause</strong><p>${incidentBrief.root_cause} with ${incidentBrief.confidence}% confidence.</p></div>
    <div><strong>Why it was ranked first</strong><p>${incidentBrief.summary}</p></div>
    <div><strong>Recommended action</strong><p>${incidentBrief.recommended_action}</p></div>
  `;
}

async function render() {
  let point;
  let ranking;
  let backend = null;

  try {
    backend = await fetchAnalysis();
    $("backendStatus").textContent = backend.source === "prometheus" ? "Prometheus data" : "API simulator";
    $("backendStatus").className = "connection online";
    point = backend.point;
    ranking = backend.ranking;
    history.push(point);
    history = history.slice(-36);
  } catch {
    $("backendStatus").textContent = "Simulator mode";
    $("backendStatus").className = "connection offline";
    point = sampleTelemetry();
    ranking = analyzeRootCause();
  }

  renderServices(point);
  renderChart();
  renderRanking(ranking);
  if (backend) {
    renderBackendWaterfall(backend.spans);
    renderBackendReleases(backend.releases);
    renderBackendAI(backend.incident);
    $("p99").textContent = `${point.p99} ms`;
    $("errors").textContent = `${point.errorRate.toFixed(1)}%`;
  } else {
    renderWaterfall(point);
    renderReleases(point);
    renderAI(point, ranking);
  }
  renderGraph(ranking);
  $("lastUpdated").textContent = `Updated ${new Date().toLocaleTimeString()}`;
}

document.querySelectorAll(".nav button").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".nav button").forEach((item) => item.classList.remove("active"));
    document.querySelectorAll(".view").forEach((view) => view.classList.add("hidden"));
    button.classList.add("active");
    $(button.dataset.view).classList.remove("hidden");
    renderChart();
  });
});

$("injectIncident").addEventListener("click", async () => {
  incident = true;
  healed = false;
  tick = 0;
  try {
    const backend = await fetchAnalysis("/api/incidents/inject", { method: "POST" });
    history = [backend.point];
  } catch {
    render();
  }
});

$("resolveIncident").addEventListener("click", async () => {
  healed = true;
  try {
    await fetch(`${API_BASE}/api/remediations`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        incident_id: $("incidentId").textContent,
        action: "increase_db_pool",
        requested_by: "dashboard",
        dry_run: true
      })
    });
    const backend = await fetchAnalysis("/api/incidents/heal", { method: "POST" });
    history = [backend.point];
  } catch {
    render();
  }
});

for (let i = 0; i < 12; i += 1) sampleTelemetry();
render();
setInterval(render, 1800);
