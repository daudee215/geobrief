const state = {
  source: { sample: "public_facilities.csv" },
  report: null,
};

const elements = {
  status: document.querySelector("#status"),
  sampleSelect: document.querySelector("#sampleSelect"),
  sampleButton: document.querySelector("#sampleButton"),
  fileInput: document.querySelector("#fileInput"),
  fileName: document.querySelector("#fileName"),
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
};

elements.sampleButton.addEventListener("click", () => {
  state.source = { sample: elements.sampleSelect.value };
  elements.fileInput.value = "";
  elements.fileName.textContent = "No file selected";
  analyze();
});

elements.fileInput.addEventListener("change", async () => {
  const file = elements.fileInput.files[0];
  if (!file) return;
  elements.fileName.textContent = file.name;
  const content = await file.text();
  state.source = { filename: file.name, content };
});

elements.analyzeButton.addEventListener("click", analyze);
elements.askButton.addEventListener("click", askQuestion);

async function analyze() {
  setStatus("Analyzing");
  try {
    const report = await postJson("/api/analyze", state.source);
    state.report = report;
    renderReport(report);
    elements.askResultBlock.hidden = true;
    setStatus("Ready");
  } catch (error) {
    setStatus("Error");
    renderError(error.message);
  }
}

async function askQuestion() {
  const question = elements.questionInput.value.trim();
  if (!question) {
    setStatus("Question required");
    return;
  }
  setStatus("Assessing");
  try {
    const payload = { ...state.source, question };
    const result = await postJson("/api/ask", payload);
    renderAssessment(result.assessment);
    setStatus("Ready");
  } catch (error) {
    setStatus("Error");
    renderError(error.message);
  }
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
    ["Geometry", metadata.geometry_types.join(", ") || "none"],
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
  elements.questionsList.innerHTML = questions
    .map((question) => {
      return `
        <article class="question-card">
          <div class="tag-row">
            <span class="tag ${question.status}">${formatStatus(question.status)}</span>
            <span class="tag">${escapeHtml(question.category)}</span>
          </div>
          <h3>${escapeHtml(question.question)}</h3>
          <p>${escapeHtml(question.reason)}</p>
          <p><strong>Missing:</strong> ${escapeHtml(question.missing.join(", ") || "none")}</p>
        </article>
      `;
    })
    .join("");
}

function renderFields(fields) {
  elements.fieldsTable.innerHTML = fields
    .map((field) => {
      return `
        <tr>
          <td>${escapeHtml(field.name)}</td>
          <td>${escapeHtml(field.inferred_role)}</td>
          <td>${escapeHtml(field.data_type)}</td>
          <td>${field.non_null_count}</td>
          <td>${field.unique_count}</td>
        </tr>
      `;
    })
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
}

function setStatus(text) {
  elements.status.textContent = text;
}

function formatStatus(status) {
  return status.replaceAll("_", " ");
}

function escapeHtml(value) {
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

analyze();

