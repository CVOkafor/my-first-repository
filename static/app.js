/* AI Financial Planner — front-end logic */

const fileList       = document.getElementById("file-list");
const addFileBtn     = document.getElementById("add-file-btn");
const analyzeBtn     = document.getElementById("analyze-btn");
const uploadSection  = document.getElementById("upload-section");
const resultsSection = document.getElementById("results-section");
const statusText     = document.getElementById("status-text");
const spinner        = document.querySelector(".spinner");
const analysisOutput = document.getElementById("analysis-output");
const resultActions  = document.getElementById("result-actions");
const resetBtn       = document.getElementById("reset-btn");
const copyBtn        = document.getElementById("copy-btn");
const template       = document.getElementById("file-row-template");

let rawMarkdown = "";  // accumulate full report text for copy

/* ── File row management ──────────────────────────────────── */

function addFileRow() {
  const clone = template.content.cloneNode(true);
  const row = clone.querySelector(".file-row");
  const removeBtn = clone.querySelector(".remove-btn");

  removeBtn.addEventListener("click", () => {
    row.remove();
    // Keep at least one row
    if (fileList.children.length === 0) addFileRow();
  });

  fileList.appendChild(clone);
}

addFileBtn.addEventListener("click", addFileRow);
addFileRow(); // Start with one row

/* ── Analyze ──────────────────────────────────────────────── */

analyzeBtn.addEventListener("click", async () => {
  const rows = [...fileList.querySelectorAll(".file-row")];
  const formData = new FormData();
  let fileCount = 0;

  for (const row of rows) {
    const fileInput  = row.querySelector(".file-input");
    const typeSelect = row.querySelector(".account-type-select");
    if (!fileInput.files[0]) continue;

    const key = `file_${fileCount}`;
    formData.append(key, fileInput.files[0]);
    formData.append(`account_type_${key}`, typeSelect.value);
    fileCount++;
  }

  if (fileCount === 0) {
    showError("Please select at least one statement file before analyzing.");
    return;
  }

  // Switch to results view
  uploadSection.classList.add("hidden");
  resultsSection.classList.remove("hidden");
  analysisOutput.classList.add("hidden");
  resultActions.classList.add("hidden");
  rawMarkdown = "";
  analysisOutput.innerHTML = "";
  setStatus("Uploading statements…");
  analyzeBtn.disabled = true;

  try {
    const res = await fetch("/analyze", { method: "POST", body: formData });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ error: res.statusText }));
      showError(err.error || "Server error.");
      return;
    }

    // Stream SSE
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const parts = buffer.split("\n\n");
      buffer = parts.pop(); // keep incomplete tail

      for (const part of parts) {
        if (!part.trim()) continue;
        const eventMatch = part.match(/^event: (\w+)/m);
        const dataMatch  = part.match(/^data: (.+)$/m);
        if (!eventMatch || !dataMatch) continue;

        const eventType = eventMatch[1];
        let payload;
        try { payload = JSON.parse(dataMatch[1]); } catch { continue; }
        const data = payload.data ?? "";

        switch (eventType) {
          case "status":
            setStatus(data);
            break;
          case "analysis_start":
            analysisOutput.classList.remove("hidden");
            break;
          case "analysis":
            rawMarkdown += data;
            renderMarkdown(rawMarkdown);
            break;
          case "analysis_end":
            spinner.classList.add("done");
            resultActions.classList.remove("hidden");
            break;
          case "error":
            showError(data);
            break;
        }
      }
    }
  } catch (err) {
    showError(`Network error: ${err.message}`);
  } finally {
    analyzeBtn.disabled = false;
  }
});

/* ── Reset ────────────────────────────────────────────────── */

resetBtn.addEventListener("click", () => {
  resultsSection.classList.add("hidden");
  uploadSection.classList.remove("hidden");
  spinner.classList.remove("done");
  rawMarkdown = "";
  analysisOutput.innerHTML = "";
});

/* ── Copy ─────────────────────────────────────────────────── */

copyBtn.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(rawMarkdown);
    copyBtn.textContent = "Copied!";
    setTimeout(() => { copyBtn.textContent = "Copy Report"; }, 2000);
  } catch {
    copyBtn.textContent = "Copy failed";
  }
});

/* ── Helpers ──────────────────────────────────────────────── */

function setStatus(msg) {
  statusText.textContent = msg;
}

function showError(msg) {
  const div = document.createElement("div");
  div.className = "error-msg";
  div.textContent = "⚠️  " + msg;
  resultsSection.appendChild(div);
  spinner.classList.add("done");
  setStatus("Something went wrong.");
}

/**
 * Very lightweight markdown → HTML renderer.
 * For a production app you'd use a library like marked.js.
 */
function renderMarkdown(md) {
  let html = escapeHtml(md)
    // Headings
    .replace(/^### (.+)$/gm, "<h3>$1</h3>")
    .replace(/^## (.+)$/gm, "<h2>$1</h2>")
    .replace(/^# (.+)$/gm, "<h1>$1</h1>")
    // Bold / italic
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\*(.+?)\*/g, "<em>$1</em>")
    // Inline code
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    // Blockquote
    .replace(/^&gt; (.+)$/gm, "<blockquote>$1</blockquote>")
    // Unordered list items
    .replace(/^[*\-] (.+)$/gm, "<li>$1</li>")
    // Ordered list items
    .replace(/^\d+\. (.+)$/gm, "<li>$1</li>")
    // Wrap consecutive <li> in <ul>
    .replace(/(<li>.*<\/li>\n?)+/gs, (m) => `<ul>${m}</ul>`)
    // Paragraphs (double newlines)
    .replace(/\n{2,}/g, "</p><p>")
    // Single newlines → <br> inside paragraphs
    .replace(/\n/g, "<br />");

  analysisOutput.innerHTML = `<p>${html}</p>`;
  // Scroll into view as content grows
  analysisOutput.scrollIntoView({ behavior: "smooth", block: "end" });
}

function escapeHtml(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
