// Interactivity for the tracker. Pages are swapped in by HTMX (hx-boost), so setup code
// runs through htmx.onLoad (for every new piece of page), and global listeners are
// attached once with event delegation.

const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/* ---------- Toasts ---------- */

function showToast(message, kind = "ok") {
  const box = document.getElementById("toasts");
  if (!box) return;
  const toast = document.createElement("div");
  toast.className = `toast ${kind}`;
  toast.setAttribute("role", kind === "error" ? "alert" : "status");
  toast.textContent = message;
  box.appendChild(toast);
  scheduleDismiss(toast);
}

function scheduleDismiss(toast) {
  if (toast.dataset.scheduled) return;
  toast.dataset.scheduled = "1";
  toast.addEventListener("click", () => toast.remove());
  setTimeout(() => {
    toast.classList.add("leaving");
    setTimeout(() => toast.remove(), 300);
  }, toast.classList.contains("error") ? 6000 : 3500);
}

// Server-sent toasts (HX-Trigger: {"toast": {...}}).
document.body.addEventListener("toast", (event) => {
  showToast(event.detail.message, event.detail.kind || "ok");
});

// Drop ?msg= from the address bar once shown, so a refresh doesn't repeat it.
function consumeFlashParam() {
  const url = new URL(location.href);
  if (url.searchParams.has("msg")) {
    url.searchParams.delete("msg");
    history.replaceState(history.state, "", url);
  }
}

/* ---------- Loading bar ---------- */

// Looked up each time: boosted navigation replaces everything inside <body>.
const progressBar = () => document.getElementById("progress");
let inFlight = 0;
document.body.addEventListener("htmx:beforeRequest", () => {
  inFlight += 1;
  progressBar()?.classList.add("active");
});
document.body.addEventListener("htmx:afterRequest", () => {
  inFlight = Math.max(0, inFlight - 1);
  if (inFlight === 0) progressBar()?.classList.remove("active");
});
document.body.addEventListener("htmx:sendError", () => {
  showToast("Can't reach the app server. Is it still running?", "error");
});

/* ---------- Count-up numbers ---------- */

function countUp(el) {
  const target = Number(el.dataset.countup);
  const places = Number(el.dataset.places || 0);
  const finalText = el.textContent;
  if (reduceMotion || !Number.isFinite(target) || target === 0) return;
  const fmt = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: places,
    maximumFractionDigits: places,
  });
  const duration = 700;
  const start = performance.now();
  const tick = (now) => {
    const t = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    el.textContent = fmt.format(target * eased);
    if (t < 1 && !done) requestAnimationFrame(tick);
    else finish();
  };
  let done = false;
  const finish = () => {
    done = true;
    el.textContent = finalText; // always end on the server's exact figure
  };
  // Background tabs pause animation frames: make sure the real number still lands.
  setTimeout(finish, duration + 150);
  requestAnimationFrame(tick);
}

/* ---------- Sortable tables ---------- */

// Grouped tables sort whole <tbody> blocks (a holding plus its detail row).
function sortUnits(table) {
  return table.classList.contains("grouped")
    ? [...table.tBodies].filter((b) => !b.classList.contains("no-match"))
    : [...table.tBodies[0].rows];
}

function sortTable(th) {
  const table = th.closest("table");
  const col = [...th.parentNode.children].indexOf(th);
  const numeric = th.dataset.sort === "num";
  const dir = th.getAttribute("aria-sort") === "ascending" ? "descending" : "ascending";
  th.parentNode.querySelectorAll("th").forEach((h) => h.removeAttribute("aria-sort"));
  th.setAttribute("aria-sort", dir);

  const valueOf = (unit) => {
    const row = unit.tagName === "TBODY" ? unit.rows[0] : unit;
    const cell = row.cells[col];
    const raw = cell?.dataset.value ?? cell?.textContent.trim() ?? "";
    return numeric ? Number(raw) || 0 : raw.toLowerCase();
  };
  const units = sortUnits(table);
  units.sort((a, b) => {
    const [x, y] = [valueOf(a), valueOf(b)];
    const cmp = numeric ? x - y : x.localeCompare(y);
    return dir === "ascending" ? cmp : -cmp;
  });
  const parent = units[0]?.parentNode;
  const noMatch = table.querySelector("tbody.no-match");
  units.forEach((u) => parent.insertBefore(u, table.classList.contains("grouped") ? noMatch : null));
}

/* ---------- Live filter ---------- */

function applyFilter(input) {
  const table = document.querySelector(input.dataset.filter);
  if (!table) return;
  const terms = input.value.toLowerCase().split(/\s+/).filter(Boolean);
  let shown = 0;
  for (const unit of sortUnits(table)) {
    const text = (unit.dataset.search || unit.textContent).toLowerCase();
    const match = terms.every((t) => text.includes(t));
    unit.hidden = !match;
    if (match) shown += 1;
  }
  const noMatch = table.querySelector("tbody.no-match");
  if (noMatch) noMatch.hidden = shown > 0;
}

document.addEventListener("input", (event) => {
  if (event.target.matches("input[data-filter]")) applyFilter(event.target);
});

/* ---------- Expandable holdings ---------- */

function toggleHolding(row) {
  const detail = row.nextElementSibling;
  if (!detail?.classList.contains("detail-row")) return;
  const open = detail.hidden;
  detail.hidden = !open;
  row.setAttribute("aria-expanded", String(open));
  row.closest("tbody").classList.toggle("open", open);
}

document.addEventListener("click", (event) => {
  const th = event.target.closest("table.sortable th[data-sort]");
  if (th) return sortTable(th);

  const row = event.target.closest("tr.main-row");
  if (row && !event.target.closest("a, button, input")) return toggleHolding(row);

  const result = event.target.closest(".search-results .result");
  if (result) return chooseResult(result);

  // Clicking elsewhere closes the search dropdown.
  if (!event.target.closest(".search-field")) clearResults();
});

/* ---------- Stock search (add purchase) ---------- */

function clearResults() {
  const box = document.getElementById("search-results");
  if (box) box.innerHTML = "";
}

function chooseResult(result) {
  const { symbol, currency, name, exchange } = result.dataset;
  document.getElementById("symbol").value = symbol;
  const chosen = document.getElementById("chosen");
  chosen.innerHTML = "";
  const badge = document.createElement("span");
  badge.className = `ccy ccy-${currency}`;
  badge.textContent = currency;
  const label = document.createElement("span");
  label.textContent = ` ${symbol} · ${name} · ${exchange}`;
  chosen.append(badge, label);
  chosen.classList.remove("hidden");
  chosen.classList.add("pop");
  document.getElementById("price-currency").textContent = `in ${currency}`;
  document.getElementById("cost-summary").dataset.currency = currency;
  clearResults();
  updateCostSummary();
  document.getElementById("shares")?.focus();
}

document.addEventListener("keydown", (event) => {
  const results = [...document.querySelectorAll(".search-results .result")];
  const inSearch = event.target.id === "symbol";
  const inResults = event.target.classList?.contains("result");

  if ((inSearch || inResults) && results.length) {
    const i = results.indexOf(event.target);
    if (event.key === "ArrowDown") {
      event.preventDefault();
      results[Math.min(i + 1, results.length - 1)].focus();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      (i <= 0 ? document.getElementById("symbol") : results[i - 1]).focus();
    } else if (event.key === "Enter" && inSearch) {
      event.preventDefault(); // pick the top match instead of submitting
      chooseResult(results[0]);
    } else if (event.key === "Escape") {
      clearResults();
      document.getElementById("symbol").focus();
    }
    return;
  }

  // Ctrl/Cmd+Enter submits the form being typed in.
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
    const form = event.target.closest?.("form");
    if (form) {
      event.preventDefault();
      form.requestSubmit();
    }
    return;
  }

  // Shortcuts, only when not typing.
  const typing = event.target.closest?.("input, textarea, select, [contenteditable]");
  if (typing || event.ctrlKey || event.metaKey || event.altKey) {
    if (event.key === "Escape" && event.target.matches?.("input[data-filter]")) {
      event.target.value = "";
      applyFilter(event.target);
      event.target.blur();
    }
    return;
  }
  if (event.key === "/") {
    const filter = document.querySelector("input[data-filter]");
    if (filter) {
      event.preventDefault();
      filter.focus();
    }
  } else if (event.key === "n") {
    document.querySelector('a[href="/lots/new"]')?.click();
  } else if ((event.key === "Enter" || event.key === " ") && event.target.matches("tr.main-row")) {
    event.preventDefault();
    toggleHolding(event.target);
  }
});

/* ---------- Live total on the purchase form ---------- */

function readNumber(id) {
  const raw = (document.getElementById(id)?.value || "").replace(/[\s,]/g, "");
  const n = Number(raw);
  return raw === "" || !Number.isFinite(n) ? null : n;
}

function updateCostSummary() {
  const summary = document.getElementById("cost-summary");
  if (!summary) return;
  const shares = readNumber("shares");
  const price = readNumber("price_per_share");
  const fee = readNumber("fee") || 0;
  const total = document.getElementById("cost-total");
  const formula = document.getElementById("cost-formula");
  if (shares === null || price === null) {
    total.textContent = "—";
    formula.textContent = "";
    summary.classList.remove("filled");
    return;
  }
  const currency = summary.dataset.currency || "";
  const fmt = (n, d = 2) =>
    n.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: Math.max(d, 6) });
  total.textContent = `${fmt(shares * price + fee)} ${currency}`.trim();
  formula.textContent = `${fmt(shares, 0)} × ${fmt(price)}${fee ? ` + ${fmt(fee)} fee` : ""}`;
  summary.classList.add("filled");
}

document.addEventListener("input", (event) => {
  if (event.target.closest("#lot-form")) updateCostSummary();
});

/* ---------- Import: drop zone and preview ---------- */

function showChosenFile(input) {
  const zone = input.closest(".dropzone");
  const label = zone?.querySelector(".dropzone-file");
  if (!label) return;
  const file = input.files[0];
  label.textContent = file ? `${file.name} · ${(file.size / 1024).toFixed(1)} KB` : "";
  zone.classList.toggle("has-file", Boolean(file));
}

document.addEventListener("change", (event) => {
  if (event.target.matches(".dropzone input[type=file]")) showChosenFile(event.target);
  if (event.target.id === "select-all") {
    document.querySelectorAll("#preview .row-check").forEach((c) => (c.checked = event.target.checked));
  }
  if (event.target.matches("#preview input[type=checkbox]")) updateImportCount();
});

["dragenter", "dragover"].forEach((type) =>
  document.addEventListener(type, (event) => {
    const zone = event.target.closest?.(".dropzone");
    if (!zone) return;
    event.preventDefault();
    zone.classList.add("dragging");
  })
);
["dragleave", "drop"].forEach((type) =>
  document.addEventListener(type, (event) => {
    const zone = event.target.closest?.(".dropzone");
    if (!zone) return;
    event.preventDefault();
    zone.classList.remove("dragging");
    if (type === "drop" && event.dataTransfer.files.length) {
      const input = zone.querySelector("input[type=file]");
      input.files = event.dataTransfer.files;
      showChosenFile(input);
    }
  })
);

function updateImportCount() {
  const checks = [...document.querySelectorAll("#preview .row-check")];
  if (!checks.length) return;
  const n = checks.filter((c) => c.checked).length;
  checks.forEach((c) => c.closest("tr").classList.toggle("dim", !c.checked));
  const button = document.getElementById("import-button");
  button.textContent = n ? `Import ${n} row${n === 1 ? "" : "s"}` : "Tick rows to import";
  button.disabled = n === 0;
  const all = document.getElementById("select-all");
  all.checked = n === checks.length;
  all.indeterminate = n > 0 && n < checks.length;
}

/* ---------- Per-swap setup ---------- */

htmx.onLoad((root) => {
  root.querySelectorAll?.("[data-countup]").forEach(countUp);
  root.querySelectorAll?.(".toast").forEach(scheduleDismiss);
  if (root.querySelector?.("#preview")) updateImportCount();
  if (root.querySelector?.("#lot-form")) updateCostSummary();
  consumeFlashParam();
});
