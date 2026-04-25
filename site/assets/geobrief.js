const state = {
  source: null,
  report: null,
  preview: null,
};

let cachedStaticMode = null;
let mapInstance = null;
let mapLayer = null;

const elements = {
  status: document.querySelector("#status"),
  sampleSelect: document.querySelector("#sampleSelect"),
  sampleButton: document.querySelector("#sampleButton"),
  fileInput: document.querySelector("#fileInput"),
  fileName: document.querySelector("#fileName"),
  dropZone: document.querySelector("#dropZone"),
  staticHint: document.querySelector("#staticHint"),
  analyzeButton: document.querySelector("#analyzeButton"),
  askButton: document.querySelector("#askButton"),
  questionInput: document.querySelector("#questionInput"),
  metadataSummary: document.querySelector("#metadataSummary"),
  themeValue: document.querySelector("#themeValue"),
  entityValue: document.querySelector("#entityValue"),
  confidenceValue: document.querySelector("#confidenceValue"),
  featureValue: document.querySelector("#featureValue"),
  capabilitiesList: document.querySelector("#capabilitiesList"),
  warningsList: document.querySelector("#warningsList"),
  questionsList: document.querySelector("#questionsList"),
  fieldsTable: document.querySelector("#fieldsTable"),
  askResultBlock: document.querySelector("#askResultBlock"),
  askResult: document.querySelector("#askResult"),
  emptyState: document.querySelector("#emptyState"),
  emptyStateButton: document.querySelector("#emptyStateButton"),
  reportContent: document.querySelector("#reportContent"),
  mapBlock: document.querySelector("#mapBlock"),
  mapContainer: document.querySelector("#mapContainer"),
  mapMeta: document.querySelector("#mapMeta"),
  blockedQuestions: document.querySelector("#blockedQuestions"),
  blockedCount: document.querySelector("#blockedCount"),
  blockedQuestionsList: document.querySelector("#blockedQuestionsList"),
  downloadMd: document.querySelector("#downloadMd"),
  downloadJson: document.querySelector("#downloadJson"),
};

if (probableStaticHost()) {
  elements.staticHint.hidden = false;
}

elements.sampleButton.addEventListener("click", () => {
  state.source = { sample: elements.sampleSelect.value };
  elements.fileInput.value = "";
  elements.fileName.textContent = "No file selected";
  analyze();
});

elements.fileInput.addEventListener("change", async () => {
  const file = elements.fileInput.files[0];
  if (!file) return;
  await loadFileIntoState(file);
});

elements.dropZone.addEventListener("dragover", (event) => {
  event.preventDefault();
  elements.dropZone.classList.add("drag-active");
});
elements.dropZone.addEventListener("dragleave", () => {
  elements.dropZone.classList.remove("drag-active");
});
elements.dropZone.addEventListener("drop", async (event) => {
  event.preventDefault();
  elements.dropZone.classList.remove("drag-active");
  const file = event.dataTransfer?.files?.[0];
  if (!file) return;
  await loadFileIntoState(file);
  analyze();
});

elements.analyzeButton.addEventListener("click", () => {
  if (!state.source) {
    state.source = { sample: elements.sampleSelect.value };
  }
  analyze();
});

elements.askButton.addEventListener("click", askQuestion);

elements.questionInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
    event.preventDefault();
    askQuestion();
  }
});

elements.emptyStateButton.addEventListener("click", () => {
  elements.sampleSelect.value = "public_facilities.csv";
  state.source = { sample: "public_facilities.csv" };
  analyze();
});

elements.downloadMd.addEventListener("click", () => downloadReport("markdown"));
elements.downloadJson.addEventListener("click", () => downloadReport("json"));

async function loadFileIntoState(file) {
  elements.fileName.textContent = file.name;
  const content = await file.text();
  state.source = { filename: file.name, content };
}

async function analyze() {
  if (!state.source) return;
  setStatus("Analyzing", "working");
  setAnalyzeButtonLoading(true);
  try {
    const [report, preview] = await Promise.all([
      requestAnalysis(state.source),
      buildPreview(state.source),
    ]);
    state.report = report;
    state.preview = preview;
    elements.emptyState.hidden = true;
    elements.reportContent.hidden = false;
    renderReport(report);
    renderMap(preview);
    elements.askResultBlock.hidden = true;
    setStatus(report.static_mode ? "Static demo" : "Ready", "ok");
  } catch (error) {
    setStatus("Error", "error");
    elements.emptyState.hidden = true;
    elements.reportContent.hidden = false;
    renderError(error.message || String(error));
  } finally {
    setAnalyzeButtonLoading(false);
  }
}

async function askQuestion() {
  const question = elements.questionInput.value.trim();
  if (!question) {
    setStatus("Question required", "error");
    return;
  }
  setStatus("Assessing", "working");
  try {
    const payload = { ...(state.source || {}), question };
    const result = await requestAssessment(payload, question);
    renderAssessment(result.assessment);
    setStatus(result.static_mode ? "Static demo" : "Ready", "ok");
  } catch (error) {
    setStatus("Error", "error");
    renderError(error.message || String(error));
  }
}

async function requestAnalysis(source) {
  if (shouldUseStaticMode()) {
    return analyzeInBrowser(source);
  }
  try {
    const data = await postJson("/api/analyze", source);
    cachedStaticMode = false;
    return data;
  } catch {
    cachedStaticMode = true;
    return analyzeInBrowser(source);
  }
}

async function requestAssessment(payload, question) {
  if (shouldUseStaticMode()) {
    const report = state.report || (await analyzeInBrowser(payload));
    return {
      assessment: assessQuestionStatic(report.metadata, question),
      metadata: report.metadata,
      semantic_profile: report.semantic_profile,
      static_mode: true,
    };
  }
  try {
    const data = await postJson("/api/ask", payload);
    cachedStaticMode = false;
    return data;
  } catch {
    cachedStaticMode = true;
    const report = state.report || (await analyzeInBrowser(payload));
    return {
      assessment: assessQuestionStatic(report.metadata, question),
      metadata: report.metadata,
      semantic_profile: report.semantic_profile,
      static_mode: true,
    };
  }
}

function shouldUseStaticMode() {
  if (cachedStaticMode !== null) return cachedStaticMode;
  return probableStaticHost();
}

function probableStaticHost() {
  return window.location.hostname.endsWith("github.io") || window.location.protocol === "file:";
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Request failed");
  }
  return data;
}

function renderReport(report) {
  const profile = report.semantic_profile;
  const metadata = report.metadata;
  elements.themeValue.textContent = profile.likely_theme;
  elements.entityValue.textContent = profile.likely_entity;
  elements.confidenceValue.textContent = profile.confidence;
  elements.featureValue.textContent = metadata.feature_count;

  renderList(elements.capabilitiesList, profile.capabilities);
  renderList(elements.warningsList, profile.warnings.length ? profile.warnings : ["No major warnings found."]);
  renderQuestions(report.questions);
  renderFields(metadata.fields);
  renderMetadata(metadata, report.display_name);
}

function renderMetadata(metadata, displayName) {
  const rows = [
    ["Name", displayName || metadata.path],
    ["Format", metadata.format],
    ["Geometry", (metadata.geometry_types || []).join(", ") || "none"],
    ["CRS", metadata.crs || "not detected"],
  ];
  elements.metadataSummary.innerHTML = rows
    .map(([label, value]) => `<span><b>${escapeHtml(label)}</b>${escapeHtml(String(value))}</span>`)
    .join("");
}

function renderList(container, items) {
  container.innerHTML = items.map((item) => `<li>${escapeHtml(item)}</li>`).join("");
}

function renderQuestions(questions) {
  const open = [];
  const blocked = [];
  for (const question of questions) {
    if (question.status === "not_answerable") blocked.push(question);
    else open.push(question);
  }
  elements.questionsList.innerHTML = open.map(renderQuestionCard).join("") || `
    <p class="hint" style="grid-column:1/-1">All proposed questions need additional data — see the section below.</p>
  `;
  if (blocked.length) {
    elements.blockedQuestions.hidden = false;
    elements.blockedCount.textContent = String(blocked.length);
    elements.blockedQuestionsList.innerHTML = blocked.map(renderQuestionCard).join("");
  } else {
    elements.blockedQuestions.hidden = true;
    elements.blockedQuestions.removeAttribute("open");
  }
}

function renderQuestionCard(question) {
  return `
    <article class="question-card ${question.status === "answerable" ? "answerable" : ""}">
      <div class="tag-row">
        <span class="tag ${question.status}">${formatStatus(question.status)}</span>
        <span class="tag">${escapeHtml(question.category)}</span>
      </div>
      <h3>${escapeHtml(question.question)}</h3>
      <p>${escapeHtml(question.reason)}</p>
      <p><strong>Missing:</strong> ${escapeHtml(question.missing.join(", ") || "none")}</p>
    </article>
  `;
}

function renderFields(fields) {
  elements.fieldsTable.innerHTML = fields
    .map((field) => `
      <tr>
        <td>${escapeHtml(field.name)}</td>
        <td><span class="role-pill" data-role="${escapeHtml(field.inferred_role)}">${formatStatus(field.inferred_role)}</span></td>
        <td>${escapeHtml(field.data_type)}</td>
        <td>${field.non_null_count}</td>
        <td>${field.unique_count}</td>
      </tr>
    `)
    .join("");
}

function renderAssessment(assessment) {
  elements.askResultBlock.hidden = false;
  elements.askResult.innerHTML = `
    <div class="tag-row">
      <span class="tag ${assessment.status}">${formatStatus(assessment.status)}</span>
      <span class="tag">${escapeHtml(assessment.category)}</span>
    </div>
    <p><strong>${escapeHtml(assessment.question)}</strong></p>
    <p>${escapeHtml(assessment.reason)}</p>
    <p><strong>Available:</strong> ${escapeHtml(assessment.available.join(", ") || "none")}</p>
    <p><strong>Missing:</strong> ${escapeHtml(assessment.missing.join(", ") || "none")}</p>
  `;
  elements.askResultBlock.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function renderError(message) {
  elements.questionsList.innerHTML = `
    <article class="question-card">
      <div class="tag-row"><span class="tag not_answerable">Error</span></div>
      <h3>Unable to analyze dataset</h3>
      <p>${escapeHtml(message)}</p>
    </article>
  `;
  elements.blockedQuestions.hidden = true;
}

function renderMap(preview) {
  if (!preview || (!preview.points?.length && !preview.geojson)) {
    elements.mapBlock.hidden = true;
    return;
  }
  if (typeof L === "undefined") {
    elements.mapBlock.hidden = true;
    return;
  }
  elements.mapBlock.hidden = false;

  if (!mapInstance) {
    mapInstance = L.map(elements.mapContainer, { scrollWheelZoom: false, attributionControl: true });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: '© <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(mapInstance);
  }
  if (mapLayer) {
    mapLayer.remove();
    mapLayer = null;
  }

  if (preview.geojson) {
    mapLayer = L.geoJSON(preview.geojson, {
      style: { color: "#176b4d", weight: 2, fillColor: "#176b4d", fillOpacity: 0.2 },
      pointToLayer: (_feature, latlng) => L.circleMarker(latlng, {
        radius: 5, color: "#0f4c39", fillColor: "#176b4d", fillOpacity: 0.85, weight: 1,
      }),
    }).addTo(mapInstance);
    elements.mapMeta.textContent = `${preview.featureCount} feature(s)`;
  } else if (preview.points?.length) {
    mapLayer = L.featureGroup(
      preview.points.map((point) =>
        L.circleMarker([point[1], point[0]], {
          radius: 5,
          color: "#0f4c39",
          fillColor: "#176b4d",
          fillOpacity: 0.85,
          weight: 1,
        })
      )
    ).addTo(mapInstance);
    elements.mapMeta.textContent = `${preview.points.length} point(s)`;
  }

  const bounds = mapLayer.getBounds?.();
  if (bounds && bounds.isValid()) {
    mapInstance.fitBounds(bounds, { padding: [24, 24], maxZoom: 14 });
  } else {
    mapInstance.setView([20, 0], 2);
  }
  setTimeout(() => mapInstance.invalidateSize(), 60);
}

function setStatus(text, state) {
  elements.status.textContent = text;
  if (state === "working") elements.status.dataset.state = "working";
  else if (state === "error") elements.status.dataset.state = "error";
  else delete elements.status.dataset.state;
}

function setAnalyzeButtonLoading(loading) {
  elements.analyzeButton.disabled = loading;
  elements.analyzeButton.textContent = loading ? "Analyzing…" : "Analyze dataset";
}

function formatStatus(status) {
  return String(status).replaceAll("_", " ");
}

function escapeHtml(value) {
  value = String(value);
  return value.replace(/[&<>"']/g, (char) => {
    const map = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#039;",
    };
    return map[char];
  });
}

function downloadReport(format) {
  if (!state.report) return;
  let content;
  let filename;
  let mime;
  if (format === "json") {
    content = JSON.stringify(state.report, null, 2);
    filename = "geobrief-report.json";
    mime = "application/json";
  } else {
    content = buildMarkdownReport(state.report);
    filename = "geobrief-report.md";
    mime = "text/markdown";
  }
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function buildMarkdownReport(report) {
  const { metadata, semantic_profile, questions, display_name } = report;
  const lines = [];
  lines.push(`# GeoBrief report — ${display_name || metadata.path}`);
  lines.push("");
  lines.push(`- **Theme:** ${semantic_profile.likely_theme}`);
  lines.push(`- **Entity:** ${semantic_profile.likely_entity}`);
  lines.push(`- **Confidence:** ${semantic_profile.confidence}`);
  lines.push(`- **Feature count:** ${metadata.feature_count}`);
  lines.push(`- **Geometry:** ${(metadata.geometry_types || []).join(", ") || "none"}`);
  lines.push(`- **CRS:** ${metadata.crs || "not detected"}`);
  lines.push("");
  lines.push("## Capabilities");
  lines.push("");
  semantic_profile.capabilities.forEach((c) => lines.push(`- ${c}`));
  lines.push("");
  lines.push("## Warnings");
  lines.push("");
  if (semantic_profile.warnings?.length) {
    semantic_profile.warnings.forEach((w) => lines.push(`- ${w}`));
  } else {
    lines.push("- No major warnings found.");
  }
  lines.push("");
  lines.push("## Questions");
  lines.push("");
  questions.forEach((q) => {
    lines.push(`### ${q.question}`);
    lines.push("");
    lines.push(`- Status: \`${q.status}\``);
    lines.push(`- Category: ${q.category}`);
    lines.push(`- Reason: ${q.reason}`);
    if (q.missing?.length) lines.push(`- Missing: ${q.missing.join(", ")}`);
    lines.push("");
  });
  lines.push("## Fields");
  lines.push("");
  lines.push("| Field | Role | Type | Non-null | Unique |");
  lines.push("| --- | --- | --- | --- | --- |");
  metadata.fields.forEach((f) => {
    lines.push(`| ${f.name} | ${f.inferred_role} | ${f.data_type} | ${f.non_null_count} | ${f.unique_count} |`);
  });
  lines.push("");
  lines.push(`_Generated by GeoBrief on ${new Date().toISOString().slice(0, 10)}._`);
  return lines.join("\n");
}

async function buildPreview(source) {
  try {
    const dataset = await readBrowserDataset(source);
    if (dataset.__rawGeoJson) {
      return { geojson: dataset.__rawGeoJson, featureCount: dataset.feature_count };
    }
    return { points: dataset.__points || [] };
  } catch {
    return null;
  }
}

async function analyzeInBrowser(source) {
  const dataset = await readBrowserDataset(source);
  const profile = buildStaticSemanticProfile(dataset);
  const cleanMetadata = stripPrivate(dataset);
  return {
    metadata: cleanMetadata,
    semantic_profile: profile,
    questions: generateStaticQuestions(cleanMetadata),
    display_name: source.sample || source.filename || cleanMetadata.path,
    static_mode: true,
  };
}

function stripPrivate(dataset) {
  const copy = { ...dataset };
  delete copy.__rawGeoJson;
  delete copy.__points;
  return copy;
}

async function readBrowserDataset(source) {
  const filename = source.sample || source.filename || "upload.csv";
  let content = source.content;
  if (!content && source.sample) {
    const response = await fetch(`../sample_data/${encodeURIComponent(source.sample)}`);
    if (!response.ok) {
      throw new Error("Static sample dataset could not be loaded.");
    }
    content = await response.text();
  }
  if (!content) {
    throw new Error("File content is required.");
  }
  const suffix = filename.toLowerCase().split(".").pop();
  if (suffix === "csv") {
    return readCsvStatic(filename, content);
  }
  if (suffix === "geojson" || suffix === "json") {
    return readGeoJsonStatic(filename, content);
  }
  throw new Error("Only CSV, GeoJSON, and JSON files are supported.");
}

function readCsvStatic(path, content) {
  const rows = parseCsv(content);
  if (!rows.length) {
    throw new Error("CSV has no rows.");
  }
  const fieldNames = Object.keys(rows[0]);
  const latField = fieldNames.find((name) => ["lat", "latitude", "y", "lat_dd"].includes(name.toLowerCase()));
  const lonField = fieldNames.find((name) => ["lon", "lng", "long", "longitude", "x", "lon_dd"].includes(name.toLowerCase()));
  const points = [];
  if (latField && lonField) {
    for (const row of rows) {
      const lat = Number(row[latField]);
      const lon = Number(row[lonField]);
      if (Number.isFinite(lat) && Number.isFinite(lon) && lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180) {
        points.push([lon, lat]);
      }
    }
  }
  return {
    path,
    format: "CSV",
    feature_count: rows.length,
    geometry_types: points.length ? ["Point"] : [],
    crs: points.length ? "EPSG:4326" : null,
    bbox: bboxFromPoints(points),
    fields: inferStaticFields(rows, fieldNames),
    sample_values: sampleValues(rows, fieldNames),
    __points: points,
  };
}

function readGeoJsonStatic(path, content) {
  const payload = JSON.parse(content);
  if (payload.type !== "FeatureCollection" || !Array.isArray(payload.features)) {
    throw new Error("GeoJSON reader expects a FeatureCollection.");
  }
  const rows = payload.features.map((feature) => feature.properties || {});
  const fieldNames = [...new Set(rows.flatMap((row) => Object.keys(row)))].sort();
  const geometryTypes = [...new Set(payload.features.map((feature) => feature.geometry?.type).filter(Boolean))].sort();
  const points = [];
  for (const feature of payload.features) {
    collectCoordinates(feature.geometry?.coordinates, points);
  }
  return {
    path,
    format: "GeoJSON",
    feature_count: payload.features.length,
    geometry_types: geometryTypes,
    crs: "EPSG:4326 (assumed GeoJSON default)",
    bbox: bboxFromPoints(points),
    fields: inferStaticFields(rows, fieldNames),
    sample_values: sampleValues(rows, fieldNames),
    __rawGeoJson: payload,
    __points: points,
  };
}

function parseCsv(content) {
  const lines = content.trim().split(/\r?\n/);
  const headers = splitCsvLine(lines[0]);
  return lines.slice(1).filter(Boolean).map((line) => {
    const values = splitCsvLine(line);
    return Object.fromEntries(headers.map((header, index) => [header, values[index] || ""]));
  });
}

function splitCsvLine(line) {
  const values = [];
  let current = "";
  let quoted = false;
  for (let index = 0; index < line.length; index += 1) {
    const char = line[index];
    if (char === '"' && line[index + 1] === '"') {
      current += '"';
      index += 1;
    } else if (char === '"') {
      quoted = !quoted;
    } else if (char === "," && !quoted) {
      values.push(current.trim());
      current = "";
    } else {
      current += char;
    }
  }
  values.push(current.trim());
  return values;
}

function inferStaticFields(rows, fieldNames) {
  return fieldNames.map((name) => {
    const values = rows.map((row) => row[name]).filter((value) => value !== undefined && value !== "");
    return {
      name,
      inferred_role: inferFieldRoleStatic(name, values),
      data_type: inferDataTypeStatic(values),
      non_null_count: values.length,
      unique_count: new Set(values.map(String)).size,
      examples: [...new Set(values.map(String))].slice(0, 5),
    };
  });
}

function inferFieldRoleStatic(name, values) {
  const tokens = tokenize(name);
  const patterns = {
    coordinate: ["lat", "latitude", "lon", "lng", "long", "longitude", "x", "y"],
    identifier: ["id", "uuid", "code", "fid", "objectid", "identifier"],
    name: ["name", "title", "label"],
    category: ["type", "class", "category", "status", "use", "kind", "mode"],
    administrative_area: ["district", "ward", "county", "state", "region", "neighborhood"],
    time: ["date", "year", "month", "time", "timestamp", "updated", "created", "opened", "assessed"],
    capacity: ["capacity", "seats", "beds", "places", "slots", "riders"],
    population: ["population", "pop", "residents", "households"],
    risk_indicator: ["risk", "hazard", "score", "index", "vulnerability", "exposure", "level"],
    measurement: ["area", "length", "height", "value", "amount", "count", "total", "density"],
  };
  for (const [role, words] of Object.entries(patterns)) {
    if (words.some((word) => tokens.has(word))) {
      return role;
    }
  }
  const dataType = inferDataTypeStatic(values);
  const uniqueRatio = new Set(values.map(String)).size / Math.max(values.length, 1);
  if (dataType === "date") return "time";
  if (dataType === "number") return uniqueRatio < 0.2 ? "category" : "measurement";
  if (dataType === "text" && uniqueRatio < 0.5) return "category";
  return "attribute";
}

function inferDataTypeStatic(values) {
  if (!values.length) return "empty";
  const numbers = values.filter((value) => Number.isFinite(Number(value))).length;
  const dates = values.filter((value) => !Number.isNaN(Date.parse(value))).length;
  if (numbers / values.length >= 0.9) return "number";
  if (dates / values.length >= 0.7) return "date";
  return "text";
}

function buildStaticSemanticProfile(metadata) {
  const allText = [
    metadata.path,
    ...metadata.fields.map((field) => field.name),
    ...Object.values(metadata.sample_values).flat(),
  ].join(" ");
  const theme = inferThemeStatic(allText);
  const roles = new Set(metadata.fields.map((field) => field.inferred_role));
  const capabilities = [];
  if (metadata.geometry_types.length) capabilities.push("Map the dataset spatially.");
  if (metadata.bbox) capabilities.push("Describe the geographic coverage and bounding extent.");
  if (roles.has("category")) capabilities.push("Compare features by category or class.");
  if (roles.has("administrative_area")) capabilities.push("Summarize records by administrative area.");
  if (roles.has("time")) capabilities.push("Explore temporal patterns or updates.");
  if (["capacity", "population", "measurement", "risk_indicator"].some((role) => roles.has(role))) {
    capabilities.push("Rank or compare numeric indicators.");
  }
  const warnings = [];
  if (!metadata.geometry_types.length) warnings.push("No geometry was detected.");
  if (metadata.crs?.includes("4326")) {
    warnings.push("Distance and area calculations should use a local projected CRS, not raw longitude/latitude.");
  }
  return {
    likely_theme: theme.name,
    likely_entity: inferEntityStatic(metadata),
    confidence: theme.confidence,
    capabilities: capabilities.length ? capabilities : ["Describe basic fields and record counts."],
    warnings,
    limitations: [
      ...(roles.has("time") ? [] : ["Change-over-time questions are not supported without a date or time field."]),
      ...(roles.has("population") ? [] : ["Equity or per-capita analysis needs population or demographic data."]),
    ],
    recommended_companion_data: ["administrative boundaries", "population or demographic layer", "street or walking network"],
  };
}

function inferThemeStatic(text) {
  const tokens = tokenize(text);
  const themes = {
    "education": ["school", "university", "college", "student", "education"],
    "healthcare": ["hospital", "clinic", "doctor", "health", "medical", "pharmacy"],
    "public services / facilities": ["facility", "service", "capacity", "public", "library", "office", "center"],
    "parks / green space": ["park", "garden", "green", "recreation", "playground"],
    "transportation": ["road", "street", "station", "stop", "route", "transit", "rail", "subway", "sbahn", "bus"],
    "hazards / risk": ["risk", "hazard", "flood", "fire", "damage", "exposure", "vulnerability", "zone"],
    "population / demographics": ["population", "income", "age", "household", "census", "density"],
  };
  let best = ["general geospatial dataset", 0];
  for (const [theme, words] of Object.entries(themes)) {
    const score = words.filter((word) => tokens.has(word)).length;
    if (score > best[1]) best = [theme, score];
  }
  if (best[1] === 0) return { name: best[0], confidence: 0.35 };
  return { name: best[0], confidence: Math.min(0.95, 0.45 + Math.log1p(best[1]) / 3).toFixed(2) };
}

function inferEntityStatic(metadata) {
  const geometryTypes = new Set(metadata.geometry_types);
  if (geometryTypes.has("Point")) return "point locations";
  if (geometryTypes.has("Polygon") || geometryTypes.has("MultiPolygon")) return "area features";
  if (geometryTypes.has("LineString") || geometryTypes.has("MultiLineString")) return "linear networks or routes";
  return "tabular records";
}

function generateStaticQuestions(metadata) {
  const signals = getSignalsStatic(metadata);
  const templates = [
    ["Where are the features located, and what is the overall spatial coverage?", "descriptive", ["geometry"], ["bbox"]],
    ["Which categories or types appear most often?", "comparative", ["category"], ["geometry"]],
    ["Which districts or neighborhoods contain the most features?", "administrative summary", ["geometry"], ["administrative_area"]],
    ["Which places may be underserved relative to population or demand?", "equity / service access", ["geometry"], ["population", "administrative_area"]],
    ["Which features are nearest to each other or to a second dataset?", "proximity", ["geometry"], ["projected_crs"]],
    ["How have the features or indicators changed over time?", "temporal", ["time"], ["measurement", "category"]],
    ["Which features have unusually high or low indicator values?", "outlier / ranking", ["measurement"], ["geometry", "category"]],
    ["Is the dataset structurally ready for GIS analysis?", "data quality", [], ["geometry", "crs", "category"]],
  ];
  return templates.map(([question, category, required, helpful]) => {
    const missingRequired = required.filter((item) => !signals.has(item));
    const missingHelpful = helpful.filter((item) => !signals.has(item));
    const status = missingRequired.length ? "not_answerable" : missingHelpful.length ? "partially_answerable" : "answerable";
    return {
      question,
      category,
      status,
      reason: status === "answerable"
        ? "The dataset includes the core signals needed for this question."
        : "The core question needs companion data or preparation.",
      available: [...required, ...helpful].filter((item) => signals.has(item)),
      missing: [...missingRequired, ...missingHelpful],
      suggested_workflow: ["Review available fields", "Add missing companion data if needed", "Run the GIS analysis"],
    };
  }).sort((a, b) => ["answerable", "partially_answerable", "not_answerable"].indexOf(a.status) - ["answerable", "partially_answerable", "not_answerable"].indexOf(b.status));
}

function assessQuestionStatic(metadata, question) {
  const signals = getSignalsStatic(metadata);
  const tokens = tokenize(question);
  const required = new Set();
  const helpful = new Set();
  let category = "data exploration";
  if (tokens.has("where") || tokens.has("located") || tokens.has("map")) {
    required.add("geometry");
    helpful.add("bbox");
    category = "descriptive";
  }
  if (["district", "districts", "neighborhood", "neighborhoods", "region"].some((word) => tokens.has(word))) {
    required.add("geometry");
    helpful.add("administrative_area");
    category = "administrative summary";
  }
  if (["near", "nearest", "within", "distance", "access", "buffer"].some((word) => tokens.has(word))) {
    required.add("geometry");
    helpful.add("projected_crs");
    category = "proximity";
  }
  if (["population", "people", "residents", "equity", "underserved", "demand", "capita"].some((word) => tokens.has(word))) {
    required.add("geometry");
    helpful.add("population");
    category = "equity / service access";
  }
  if (["change", "changed", "trend", "time", "year", "before", "after"].some((word) => tokens.has(word))) {
    required.add("time");
    helpful.add("measurement");
    category = "temporal";
  }
  if (["type", "types", "category", "class", "status"].some((word) => tokens.has(word))) {
    required.add("category");
    category = "comparative";
  }
  if (!required.size && !helpful.size) helpful.add("geometry");
  const missingRequired = [...required].filter((item) => !signals.has(item));
  const missingHelpful = [...helpful].filter((item) => !signals.has(item));
  const status = missingRequired.length ? "not_answerable" : missingHelpful.length ? "partially_answerable" : "answerable";
  return {
    question,
    category,
    status,
    reason: status === "answerable"
      ? "The dataset includes the main signals needed for this question."
      : "The core question is possible, but stronger analysis needs companion data or preparation.",
    available: [...required, ...helpful].filter((item) => signals.has(item)),
    missing: [...missingRequired, ...missingHelpful],
    suggested_workflow: ["Confirm field meanings", "Add missing companion data", "Run the appropriate GIS operation"],
  };
}

function getSignalsStatic(metadata) {
  const roles = new Set(metadata.fields.map((field) => field.inferred_role));
  const signals = new Set([...roles]);
  if (metadata.geometry_types.length) signals.add("geometry");
  if (metadata.bbox) signals.add("bbox");
  if (metadata.crs) signals.add("crs");
  if (metadata.crs && !metadata.crs.includes("4326")) signals.add("projected_crs");
  if (["capacity", "population", "measurement", "risk_indicator"].some((role) => roles.has(role))) signals.add("measurement");
  return signals;
}

function sampleValues(rows, fieldNames) {
  return Object.fromEntries(fieldNames.map((field) => [field, [...new Set(rows.map((row) => row[field]).filter(Boolean).map(String))].slice(0, 5)]));
}

function bboxFromPoints(points) {
  if (!points.length) return null;
  const xs = points.map((point) => point[0]);
  const ys = points.map((point) => point[1]);
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}

function collectCoordinates(value, points) {
  if (!Array.isArray(value)) return;
  if (value.length >= 2 && Number.isFinite(Number(value[0])) && Number.isFinite(Number(value[1])) && !Array.isArray(value[0])) {
    points.push([Number(value[0]), Number(value[1])]);
    return;
  }
  value.forEach((child) => collectCoordinates(child, points));
}

function tokenize(text) {
  return new Set(String(text).toLowerCase().split(/[^a-z0-9]+/).filter(Boolean));
}
