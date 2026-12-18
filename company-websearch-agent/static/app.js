const HISTORY_KEY = "company_websearch_history_v1";

const PLATFORM_META = [
  { key: "website", field: "website_url", label: "Official Website", icon: "🌐" },
  { key: "instagram", field: "instagram_url", label: "Instagram", icon: "📸" },
  { key: "facebook", field: "facebook_url", label: "Facebook", icon: "📘" },
  { key: "x", field: "x_url", label: "X (Twitter)", icon: "𝕏" },
  { key: "linkedin", field: "linkedin_url", label: "LinkedIn", icon: "💼" },
  { key: "email", field: "email_address", label: "Contact Email", icon: "📧", isEmail: true },
];

const form = document.getElementById("searchForm");
const companyInput = document.getElementById("companyName");
const cityInput = document.getElementById("city");
const emailInput = document.getElementById("email");
const modeSelect = document.getElementById("mode");
const apiKeyInput = document.getElementById("apiKey");
const demoCheckbox = document.getElementById("demoMode");
const submitBtn = document.getElementById("submitBtn");
const submitBtnText = document.getElementById("submitBtnText");
const errorBanner = document.getElementById("errorBanner");
const envStatusPill = document.getElementById("envStatusPill");
const apiKeyHint = document.getElementById("apiKeyHint");

const emptyState = document.getElementById("emptyState");
const resultsContainer = document.getElementById("resultsContainer");
const resultHeading = document.getElementById("resultHeading");
const resultSubheading = document.getElementById("resultSubheading");
const resultModeBadge = document.getElementById("resultModeBadge");
const creditsBadge = document.getElementById("creditsBadge");
const urlsGrid = document.getElementById("urlsGrid");
const topResultsList = document.getElementById("topResultsList");
const queriesList = document.getElementById("queriesList");
const topResultsCount = document.getElementById("topResultsCount");
const queriesCount = document.getElementById("queriesCount");
const historyList = document.getElementById("historyList");
const demoNotice = document.getElementById("demoNotice");

let currentResult = null;
let hasEnvKey = false;

function showError(msg) {
  errorBanner.textContent = msg;
  errorBanner.classList.remove("hidden");
}

function clearError() {
  errorBanner.textContent = "";
  errorBanner.classList.add("hidden");
}

async function loadHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    hasEnvKey = Boolean(data.has_env_api_key);
    if (hasEnvKey) {
      envStatusPill.textContent = "SERPER_API_KEY configured (.env)";
      envStatusPill.classList.add("ready");
      apiKeyHint.textContent = "Loaded from .env (override optional)";
    } else {
      envStatusPill.textContent = "Enter Serper API Key or use Demo Mode";
      envStatusPill.classList.add("needs-key");
      apiKeyHint.textContent = "Required unless Demo Mode is checked";
    }
  } catch {
    envStatusPill.textContent = "Backend unreachable";
  }
}

function loadHistory() {
  try {
    return JSON.parse(localStorage.getItem(HISTORY_KEY) || "[]");
  } catch {
    return [];
  }
}

function saveHistory(result) {
  const list = loadHistory().filter(
    (item) =>
      !(
        item.company_name.toLowerCase() === result.company_name.toLowerCase() &&
        item.city.toLowerCase() === result.city.toLowerCase()
      )
  );
  list.unshift({
    company_name: result.company_name,
    city: result.city,
    saved_at: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    result,
  });
  localStorage.setItem(HISTORY_KEY, JSON.stringify(list.slice(0, 10)));
  renderHistory();
}

function renderHistory() {
  const list = loadHistory();
  historyList.replaceChildren();
  if (!list.length) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = "No searches run in this browser yet.";
    historyList.appendChild(p);
    return;
  }

  list.forEach((entry) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "history-item";

    const title = document.createElement("strong");
    title.textContent = entry.company_name;

    const meta = document.createElement("small");
    meta.textContent = `${entry.city || "No city"} · ${entry.saved_at}${
      entry.result.demo_mode ? " · Demo" : ""
    }`;

    btn.append(title, meta);
    btn.addEventListener("click", () => {
      companyInput.value = entry.company_name;
      cityInput.value = entry.city;
      renderResult(entry.result);
    });
    historyList.appendChild(btn);
  });
}

function copyText(text, btn) {
  navigator.clipboard.writeText(text).then(() => {
    const orig = btn.textContent;
    btn.textContent = "Copied!";
    setTimeout(() => {
      btn.textContent = orig;
    }, 1400);
  });
}

function formatBreakdown(sb) {
  return `Title ${sb.company_match}/40 · Link ${sb.url_handle_match}/35 · Rank ${sb.rank_authority}/18 · Quality ${sb.url_quality}/7`;
}

function renderResult(data) {
  currentResult = data;
  emptyState.classList.add("hidden");
  resultsContainer.classList.remove("hidden");

  resultHeading.textContent = data.company_name;
  resultSubheading.textContent = data.city ? `Location: ${data.city}` : "Location: Global / Unspecified";

  if (data.demo_mode) {
    resultModeBadge.textContent = "Demo Mode (Simulated)";
    resultModeBadge.className = "tag tag-amber";
    demoNotice.classList.remove("hidden");
  } else {
    resultModeBadge.textContent = "Serper Live";
    resultModeBadge.className = "tag tag-green";
    demoNotice.classList.add("hidden");
  }
  creditsBadge.textContent = `${data.credits_used} Serper credit${data.credits_used === 1 ? "" : "s"}`;

  // Render one card per platform
  urlsGrid.replaceChildren();
  PLATFORM_META.forEach(({ key, field, label, icon, isEmail }) => {
    const url = data[field];
    const detail = (data.details && data.details[key]) || {};

    const card = document.createElement("div");
    card.className = `url-card ${url ? "found" : "missing"}`;

    const head = document.createElement("div");
    head.className = "url-card-head";

    const pLabel = document.createElement("div");
    pLabel.className = "platform-label";
    pLabel.textContent = `${icon} ${label}`;
    head.appendChild(pLabel);

    if (url && typeof detail.score === "number") {
      const conf = document.createElement("span");
      conf.className = "conf-badge";
      conf.textContent = `${Math.round(detail.score)}/100`;
      head.appendChild(conf);
    }

    card.appendChild(head);

    if (url) {
      const link = document.createElement("a");
      link.className = "url-link";
      link.href = isEmail ? `mailto:${url}` : url;
      if (!isEmail) {
        link.target = "_blank";
        link.rel = "noopener noreferrer";
      }
      link.textContent = url;
      card.appendChild(link);
    } else {
      const missing = document.createElement("span");
      missing.className = "muted";
      missing.textContent = "Not found";
      card.appendChild(missing);
    }

    const sb = detail.score_breakdown;
    if (url && sb) {
      const breakdownEl = document.createElement("div");
      breakdownEl.className = "score-breakdown";
      breakdownEl.textContent = formatBreakdown(sb);
      card.appendChild(breakdownEl);
    }

    const foot = document.createElement("div");
    foot.className = "url-card-foot";

    const reason = document.createElement("span");
    reason.className = "reason-text";
    reason.textContent = detail.reason || "";
    foot.appendChild(reason);

    if (url) {
      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn-ghost btn-sm";
      copyBtn.textContent = "Copy";
      copyBtn.addEventListener("click", () => copyText(url, copyBtn));
      foot.appendChild(copyBtn);
    }

    card.appendChild(foot);
    urlsGrid.appendChild(card);
  });

  // Render Top Results
  topResultsList.replaceChildren();
  const topResults = data.top_results || [];
  topResultsCount.textContent = String(topResults.length);

  if (!topResults.length) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = "No search results returned.";
    topResultsList.appendChild(p);
  } else {
    topResults.forEach((item) => {
      const row = document.createElement("div");
      row.className = "top-result-item";

      const meta = document.createElement("div");
      meta.className = "top-result-meta";

      const leftTags = document.createElement("div");
      leftTags.className = "badge-row";

      const sb = item.score_breakdown;
      const passed = sb ? sb.passed_threshold : item.score >= 50;

      const catTag = document.createElement("span");
      catTag.className = `tag ${passed ? "tag-blue" : "tag-neutral"}`;
      catTag.textContent = `${item.category} · ${item.score}/100`;

      const statusTag = document.createElement("span");
      statusTag.className = `tag ${passed ? "tag-green" : "tag-amber"}`;
      statusTag.textContent = passed ? "Verified" : "Rejected";

      leftTags.append(catTag, statusTag);

      const domainSpan = document.createElement("span");
      domainSpan.className = "muted";
      domainSpan.textContent = item.domain;

      meta.append(leftTags, domainSpan);

      const h3 = document.createElement("h3");
      h3.textContent = item.title || item.link;

      const link = document.createElement("a");
      link.className = "url-link";
      link.href = item.link;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = item.link;

      row.append(meta, h3, link);

      if (sb) {
        const sbLine = document.createElement("div");
        sbLine.className = "score-breakdown";
        sbLine.textContent = sb.disqualification_reason || formatBreakdown(sb);
        row.appendChild(sbLine);
      }

      if (item.snippet) {
        const snip = document.createElement("p");
        snip.textContent = item.snippet;
        row.appendChild(snip);
      }
      topResultsList.appendChild(row);
    });
  }

  // Render Queries
  queriesList.replaceChildren();
  const queries = data.queries_executed || [];
  queriesCount.textContent = String(queries.length);
  queries.forEach((q) => {
    const item = document.createElement("div");
    item.className = "query-item";

    const tag = document.createElement("span");
    tag.className = "tag tag-neutral";
    tag.textContent = q.category;

    const code = document.createElement("code");
    code.textContent = q.query;

    item.append(tag, code);
    queriesList.appendChild(item);
  });
}

async function runSearch(event) {
  event.preventDefault();
  clearError();

  const companyName = companyInput.value.trim();
  const city = cityInput.value.trim();
  const email = emailInput.value.trim();
  const mode = modeSelect.value;
  const apiKey = apiKeyInput.value.trim();
  const demoMode = demoCheckbox.checked;

  if (!companyName) {
    showError("Please enter a Company Name.");
    companyInput.focus();
    return;
  }

  if (!demoMode && !apiKey && !hasEnvKey) {
    showError(
      "No Serper API key found in .env. Paste your Serper API key above or check Demo Mode."
    );
    return;
  }

  submitBtn.disabled = true;
  submitBtnText.textContent = "Querying Serper API…";

  try {
    const res = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        company_name: companyName,
        city,
        email,
        mode,
        api_key: apiKey || null,
        demo_mode: demoMode,
      }),
    });

    const body = await res.json();
    if (!res.ok) {
      throw new Error(body.detail || `Request failed (${res.status})`);
    }

    renderResult(body);
    saveHistory(body);
  } catch (err) {
    showError(err.message || "Unexpected error during search.");
  } finally {
    submitBtn.disabled = false;
    submitBtnText.textContent = "Search & Extract URLs";
  }
}

function downloadFile(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function exportFilename(ext) {
  const slug = currentResult.company_name.toLowerCase().replace(/[^a-z0-9]+/g, "-");
  return `${slug || "company"}-links.${ext}`;
}

function toCsvCell(val) {
  const s = String(val ?? "");
  return `"${s.replace(/"/g, '""')}"`;
}

// Event Listeners
form.addEventListener("submit", runSearch);

document.getElementById("toggleKeyBtn").addEventListener("click", (e) => {
  const isPw = apiKeyInput.type === "password";
  apiKeyInput.type = isPw ? "text" : "password";
  e.target.textContent = isPw ? "Hide" : "Show";
});

document.getElementById("clearHistoryBtn").addEventListener("click", () => {
  localStorage.removeItem(HISTORY_KEY);
  renderHistory();
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    companyInput.value = chip.dataset.company || "";
    cityInput.value = chip.dataset.city || "";
    form.requestSubmit();
  });
});

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
    btn.classList.add("active");
    document.getElementById(btn.dataset.tab).classList.remove("hidden");
  });
});

document.getElementById("copyJsonBtn").addEventListener("click", (e) => {
  if (!currentResult) return;
  copyText(JSON.stringify(currentResult, null, 2), e.target);
});

document.getElementById("downloadJsonBtn").addEventListener("click", () => {
  if (!currentResult) return;
  downloadFile(
    exportFilename("json"),
    JSON.stringify(currentResult, null, 2),
    "application/json"
  );
});

document.getElementById("downloadCsvBtn").addEventListener("click", () => {
  if (!currentResult) return;
  const headers = [
    "company_name",
    "city",
    "website_url",
    "instagram_url",
    "facebook_url",
    "x_url",
    "linkedin_url",
    "email_address",
    "demo_mode",
    "credits_used",
  ];
  const row = headers.map((h) => toCsvCell(currentResult[h])).join(",");
  const csv = `${headers.join(",")}\n${row}\n`;
  downloadFile(exportFilename("csv"), csv, "text/csv;charset=utf-8");
});

loadHealth();
renderHistory();
