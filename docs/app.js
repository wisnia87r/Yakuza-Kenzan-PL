const REPO_SLUG = "wisnia87r/Yakuza-Kenzan-PL";
const STORAGE_KEY = "kenzan_pl_pending_edits_v1";
const PAGE_SIZE = 40;

const TAG_RE = /<[^>]+>/g;
const FMT_RE = /%(?:\d+\$)?[-+#0 ]*\d*(?:\.\d+)?[diuxXfFeEgGsScp%]/g;
const CYR_RE = /[\u0400-\u04FF]/;

const state = {
  manifest: null,
  allRows: [],       // { id, cat, file, idx, ctx, en, pl, enLow, plLow, ctxLow }
  byFile: new Map(), // file -> [row, ...]
  edits: loadEdits(),// key ("file#idx") -> { file, idx, ctx, en, old, new }
  category: "all",
  query: "",
  field: "all",
  page: 1,
  filtered: [],
  activeRow: null,
};

function rowKey(file, idx) {
  return `${file}#${idx}`;
}

function loadEdits() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
  } catch {
    return {};
  }
}

function saveEdits() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state.edits));
  updateQueueBadges();
}

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function highlight(text, q) {
  const safe = escapeHtml(text);
  if (!q || q.length < 2) return safe;
  const escQ = q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return safe.replace(new RegExp(escQ, "gi"), (m) => `<mark>${m}</mark>`);
}

function renderKenzanPreview(plText) {
  // Convert <Color:R,G,B,A> ... <Color:Default> to styled spans
  let html = escapeHtml(plText);
  let openSpans = 0;
  html = html.replace(/&lt;Color:(\d+),(\d+),(\d+),(\d+)&gt;/g, (_, r, g, b) => {
    openSpans++;
    return `<span style="color: rgb(${r},${g},${b})">`;
  });
  html = html.replace(/&lt;Color:Default&gt;/g, () => {
    if (openSpans > 0) { openSpans--; return "</span>"; }
    return "";
  });
  html = html.replace(/&lt;Sign:([^&]+)&gt;/g, `<span style="color:#7dd3fc">[Przycisk $1]</span>`);
  while (openSpans-- > 0) html += "</span>";
  return html;
}

function validateText(file, en, pl) {
  const errors = [];
  const warnings = [];
  if (!pl.trim()) errors.push("Tekst nie może być pusty.");
  if (CYR_RE.test(pl)) errors.push("Wykryto niedozwolone znaki cyrylicy.");

  const enTags = (en.match(TAG_RE) || []).slice().sort().join("|");
  const plTags = (pl.match(TAG_RE) || []).slice().sort().join("|");
  if (enTags !== plTags) {
    errors.push(`Tagi techniczne (<Color:...>, <Sign:...>) muszą pozostać dokładnie takie jak w oryginale!`);
  }
  const enFmt = (en.match(FMT_RE) || []).slice().sort().join("|");
  const plFmt = (pl.match(FMT_RE) || []).slice().sort().join("|");
  if (enFmt !== plFmt) {
    errors.push(`Znaczniki formatujące (%s, %d) muszą pozostać dokładnie takie jak w oryginale!`);
  }

  const lines = pl.split("\n");
  const maxVis = Math.max(...lines.map((l) => l.replace(TAG_RE, "").length));
  if (file.startsWith("msg/")) {
    if (lines.length > 3) warnings.push(`Uwaga: ${lines.length} linie — ramka dialogowa w grze mieści czysto 3 linie.`);
    if (maxVis > 64) warnings.push(`Uwaga: najdłuższa linia ma ${maxVis} znaków (zalecane maks. 62–64). Użyj przycisku „Zawiń do 3 linii”.`);
  }
  if (file.startsWith("auth/")) {
    const bytes = new TextEncoder().encode(pl).length;
    if (bytes > 245) errors.push(`Napis w przerywniku przekracza limit bufora gry (${bytes} / 245 bajtów).`);
  }
  return { errors, warnings, lineCount: lines.length, maxVis };
}

function smartWrap(text, maxChars = 62) {
  // Keep tags attached to words, reflow cleanly into <=3 lines if possible
  const flat = text.replace(/\s*\n\s*/g, " ").replace(/\s+/g, " ").trim();
  if (!flat) return flat;
  const words = flat.split(" ");
  const build = (limit) => {
    const lines = [];
    let cur = "";
    for (const w of words) {
      const cand = cur ? `${cur} ${w}` : w;
      const visLen = cand.replace(TAG_RE, "").length;
      if (cur && visLen > limit) {
        lines.push(cur);
        cur = w;
      } else {
        cur = cand;
      }
    }
    if (cur) lines.push(cur);
    return lines;
  };
  let lines = build(maxChars);
  if (lines.length > 3) {
    const wider = build(64);
    if (wider.length <= 3) lines = wider;
  }
  return lines.join("\n");
}

async function init() {
  const statusEl = document.getElementById("loadStatus");
  try {
    const mRes = await fetch("data/manifest.json");
    if (!mRes.ok) throw new Error("Brak pliku data/manifest.json");
    state.manifest = await mRes.json();

    let loaded = 0;
    const total = state.manifest.bundles.length;
    const promises = state.manifest.bundles.map(async (b) => {
      const r = await fetch(`data/${b.file}`);
      const rows = await r.json();
      loaded++;
      statusEl.textContent = `⏳ Ładowanie bazy tłumaczenia (${loaded}/${total})…`;
      return { cat: b.category, rows };
    });

    const parts = await Promise.all(promises);
    const all = [];
    for (const p of parts) {
      for (const item of p.rows) {
        const [file, idx, ctx, en, pl] = item;
        const row = {
          key: rowKey(file, idx),
          cat: p.cat,
          file,
          idx,
          ctx,
          en,
          pl,
          enLow: en.toLowerCase(),
          plLow: pl.toLowerCase(),
          ctxLow: `${file} ${ctx}`.toLowerCase(),
        };
        all.push(row);
        if (!state.byFile.has(file)) state.byFile.set(file, []);
        state.byFile.get(file).push(row);
      }
    }
    state.allRows = all;
    statusEl.textContent = `✅ Załadowano ${all.length.toLocaleString("pl-PL")} linii tłumaczenia`;
    statusEl.classList.add("ready");
    document.getElementById("statsInfo").textContent =
      `${state.manifest.stats.total_files.toLocaleString("pl-PL")} plików · Aktualizacja: ${state.manifest.updated_utc}`;

    updateQueueBadges();
    applyFilter();
  } catch (err) {
    statusEl.textContent = `❌ Błąd ładowania bazy: ${err.message}`;
  }
}

function updateQueueBadges() {
  const count = Object.keys(state.edits).length;
  document.getElementById("queueCount").textContent = count;
  document.getElementById("tabEditedCount").textContent = count;
}

function applyFilter() {
  const q = state.query.trim().toLowerCase();
  const cat = state.category;
  const field = state.field;

  let list = state.allRows;
  if (cat === "edited") {
    list = list.filter((r) => Boolean(state.edits[r.key]));
  } else if (cat !== "all") {
    list = list.filter((r) => r.cat === cat);
  }

  if (q) {
    list = list.filter((r) => {
      const editedPl = state.edits[r.key]?.new?.toLowerCase() || "";
      if (field === "pl") return r.plLow.includes(q) || editedPl.includes(q);
      if (field === "en") return r.enLow.includes(q);
      if (field === "ctx") return r.ctxLow.includes(q);
      return r.plLow.includes(q) || r.enLow.includes(q) || r.ctxLow.includes(q) || editedPl.includes(q);
    });
  }

  state.filtered = list;
  state.page = 1;
  renderResults();
}

function renderResults() {
  const total = state.filtered.length;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  if (state.page > totalPages) state.page = totalPages;

  const start = (state.page - 1) * PAGE_SIZE;
  const slice = state.filtered.slice(start, start + PAGE_SIZE);
  const q = state.query.trim();

  document.getElementById("resultsCount").textContent =
    total === 0
      ? "Brak wyników dla podanych filtrów."
      : `Znaleziono ${total.toLocaleString("pl-PL")} linii (strona ${state.page} z ${totalPages})`;

  const listEl = document.getElementById("resultsList");
  listEl.innerHTML = slice
    .map((r) => {
      const ed = state.edits[r.key];
      const curPl = ed ? ed.new : r.pl;
      return `
        <article class="entry-card ${ed ? "is-edited" : ""}">
          <div>
            <div class="entry-meta">
              <span class="pill">${escapeHtml(r.file)}#${r.idx}</span>
              ${r.ctx ? `<span class="pill pill-speaker">👤 ${highlight(r.ctx, q)}</span>` : ""}
              ${ed ? `<span class="pill pill-edited">✏ Zmieniono lokalnie</span>` : ""}
            </div>
            <div class="entry-grid">
              <div>
                <div class="entry-col-label">Angielski (EN)</div>
                <div class="entry-text en">${highlight(r.en, q)}</div>
              </div>
              <div>
                <div class="entry-col-label">Polski (PL)</div>
                <div class="entry-text pl">${highlight(curPl, q)}</div>
              </div>
            </div>
          </div>
          <div>
            <button class="btn btn-ghost btn-edit-row" data-key="${escapeHtml(r.key)}" type="button">
              ✏ Popraw
            </button>
          </div>
        </article>
      `;
    })
    .join("");

  const pagHtml = totalPages > 1
    ? `
      <button class="btn-mini" ${state.page <= 1 ? "disabled" : ""} data-page="${state.page - 1}">← Poprzednia</button>
      <span>${state.page} / ${totalPages}</span>
      <button class="btn-mini" ${state.page >= totalPages ? "disabled" : ""} data-page="${state.page + 1}">Następna →</button>
    `
    : "";
  document.getElementById("pagination").innerHTML = pagHtml;
  document.getElementById("paginationBottom").innerHTML = pagHtml;
}

function openEditModal(key) {
  const row = state.allRows.find((r) => r.key === key);
  if (!row) return;
  state.activeRow = row;
  const ed = state.edits[row.key];

  document.getElementById("editTitle").textContent = `Edytuj: ${row.file} (linia #${row.idx})`;
  document.getElementById("editMeta").textContent = row.ctx ? `Postać / kontekst: ${row.ctx}` : `Kategoria: ${row.cat}`;
  document.getElementById("editEn").textContent = row.en;
  document.getElementById("editPl").value = ed ? ed.new : row.pl;
  document.getElementById("previewSpeaker").textContent = (row.ctx || "Postać").split(",")[0].trim();

  // Hide & reset context box
  const ctxBox = document.getElementById("contextBox");
  ctxBox.classList.add("hidden");
  ctxBox.innerHTML = "";
  document.getElementById("btnToggleContext").textContent = "👁 Pokaż sąsiednie kwestie w tej scenie (kontekst)";

  updateEditPreview();
  document.getElementById("editModal").classList.remove("hidden");
  document.getElementById("editPl").focus();
}

function updateEditPreview() {
  const row = state.activeRow;
  if (!row) return;
  const val = document.getElementById("editPl").value;
  const check = validateText(row.file, row.en, val);

  document.getElementById("previewText").innerHTML = renderKenzanPreview(val);
  document.getElementById("editMetrics").innerHTML = `
    <span>Linie: <strong>${check.lineCount}</strong> / 3</span>
    <span>Najdłuższa linia: <strong>${check.maxVis}</strong> znaków</span>
    <span>Bajty UTF-8: <strong>${new TextEncoder().encode(val).length}</strong></span>
  `;

  const valBox = document.getElementById("editValidation");
  const saveBtn = document.getElementById("btnSaveEdit");
  if (check.errors.length) {
    valBox.innerHTML = check.errors.map((e) => `<div class="val-err">❌ ${escapeHtml(e)}</div>`).join("");
    saveBtn.disabled = true;
  } else if (check.warnings.length) {
    valBox.innerHTML = check.warnings.map((w) => `<div class="val-warn">⚠ ${escapeHtml(w)}</div>`).join("");
    saveBtn.disabled = false;
  } else {
    valBox.innerHTML = `<div class="val-ok">✅ Tagi, kodowanie i długość w porządku!</div>`;
    saveBtn.disabled = false;
  }
}

function buildIssuePayload() {
  const items = Object.values(state.edits);
  const nick = document.getElementById("authorNick").value.trim() || "Anonimowy gracz";
  const note = document.getElementById("authorNote").value.trim();

  const patchObj = {
    format: "KENZAN_PL_PATCH_V1",
    author: nick,
    note,
    changes: items.map((x) => ({ file: x.file, idx: x.idx, new: x.new })),
  };

  const tableRows = items
    .map((x) => {
      const f = `${x.file}#${x.idx}`;
      const oldS = x.old.replace(/\n/g, " / ").replace(/\|/g, "\\|");
      const newS = x.new.replace(/\n/g, " / ").replace(/\|/g, "\\|");
      return `| \`${f}\` | ${oldS} | ${newS} |`;
    })
    .join("\n");

  const title = `[Poprawka tłumaczenia] ${items.length} ${items.length === 1 ? "linia" : "linii"}${note ? " — " + note.slice(0, 60) : ""}`;
  const body = [
    `### Propozycja poprawek spolszczenia Yakuza: Kenzan! PL`,
    `- **Autor zgłoszenia:** ${nick}`,
    note ? `- **Opis:** ${note}` : null,
    `- **Liczba zmienionych linii:** ${items.length}`,
    ``,
    `#### Podgląd zmian (PRZED → PO)`,
    `| Plik | PRZED | PO |`,
    `|---|---|---|`,
    tableRows,
    ``,
    `> **Instrukcja dla opiekuna (\`wisnia87r\`):** Aby automatycznie scalić te poprawki do głównego repozytorium i zaktualizować stronę, dodaj temu zgłoszeniu etykietę **\`zaakceptowane\`** (albo napisz komentarz \`/akceptuj\`).`,
    ``,
    `<details><summary>Dane techniczne dla automatu (nie edytuj)</summary>`,
    ``,
    "```json",
    JSON.stringify(patchObj, null, 2),
    "```",
    `</details>`,
  ]
    .filter((l) => l !== null)
    .join("\n");

  return { title, body, patchObj };
}

function openQueueModal() {
  const items = Object.values(state.edits);
  const listEl = document.getElementById("queueList");
  const submitBtn = document.getElementById("btnSubmitGithub");
  document.getElementById("copyFallback").classList.add("hidden");

  if (!items.length) {
    listEl.innerHTML = `<div class="readonly-box">Nie masz jeszcze żadnych zapisanych poprawek. Wyszukaj dowolną kwestię i kliknij <strong>✏ Popraw</strong>.</div>`;
    submitBtn.disabled = true;
  } else {
    submitBtn.disabled = false;
    listEl.innerHTML = items
      .map((x) => {
        const key = rowKey(x.file, x.idx);
        return `
          <div class="queue-item">
            <div class="queue-item-head">
              <span><code>${escapeHtml(key)}</code> ${x.ctx ? `· ${escapeHtml(x.ctx)}` : ""}</span>
              <button class="btn-mini btn-remove-edit" data-key="${escapeHtml(key)}" type="button">Usuń</button>
            </div>
            <div class="diff-old"><strong>PRZED:</strong> ${escapeHtml(x.old)}</div>
            <div class="diff-new"><strong>PO:</strong> ${escapeHtml(x.new)}</div>
          </div>
        `;
      })
      .join("");
  }
  document.getElementById("queueModal").classList.remove("hidden");
}

// Event wiring
let searchTimer = null;
document.getElementById("searchInput").addEventListener("input", (e) => {
  state.query = e.target.value;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(applyFilter, 120);
});

document.getElementById("searchField").addEventListener("change", (e) => {
  state.field = e.target.value;
  applyFilter();
});

document.getElementById("categoryTabs").addEventListener("click", (e) => {
  const btn = e.target.closest(".tab");
  if (!btn) return;
  document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
  btn.classList.add("active");
  state.category = btn.dataset.cat;
  applyFilter();
});

document.addEventListener("click", (e) => {
  const editBtn = e.target.closest(".btn-edit-row");
  if (editBtn) { openEditModal(editBtn.dataset.key); return; }

  const pageBtn = e.target.closest("[data-page]");
  if (pageBtn && !pageBtn.disabled) {
    state.page = Number(pageBtn.dataset.page);
    renderResults();
    window.scrollTo({ top: 0, behavior: "smooth" });
    return;
  }

  const closeTarget = e.target.closest("[data-close]");
  if (closeTarget) {
    document.getElementById(closeTarget.dataset.close).classList.add("hidden");
    return;
  }

  const remBtn = e.target.closest(".btn-remove-edit");
  if (remBtn) {
    delete state.edits[remBtn.dataset.key];
    saveEdits();
    openQueueModal();
    renderResults();
  }
});

document.getElementById("editPl").addEventListener("input", updateEditPreview);

document.getElementById("btnWrapText").addEventListener("click", () => {
  const ta = document.getElementById("editPl");
  ta.value = smartWrap(ta.value, 62);
  updateEditPreview();
});

document.getElementById("btnRestoreOrig").addEventListener("click", () => {
  if (!state.activeRow) return;
  document.getElementById("editPl").value = state.activeRow.pl;
  updateEditPreview();
});

document.getElementById("btnToggleContext").addEventListener("click", () => {
  const row = state.activeRow;
  if (!row) return;
  const box = document.getElementById("contextBox");
  if (!box.classList.contains("hidden")) {
    box.classList.add("hidden");
    return;
  }
  const siblings = state.byFile.get(row.file) || [];
  const pos = siblings.findIndex((s) => s.idx === row.idx);
  const win = siblings.slice(Math.max(0, pos - 3), Math.min(siblings.length, pos + 4));
  box.innerHTML = win
    .map((s) => {
      const cur = state.edits[s.key]?.new || s.pl;
      return `
        <div class="ctx-line ${s.idx === row.idx ? "current" : ""}">
          <strong>#${s.idx}</strong> ${s.ctx ? `<em>(${escapeHtml(s.ctx)})</em>` : ""}<br/>
          <span>${escapeHtml(cur)}</span>
        </div>
      `;
    })
    .join("");
  box.classList.remove("hidden");
});

document.getElementById("btnSaveEdit").addEventListener("click", () => {
  const row = state.activeRow;
  if (!row) return;
  const newVal = document.getElementById("editPl").value;
  if (newVal === row.pl) {
    delete state.edits[row.key];
  } else {
    state.edits[row.key] = {
      file: row.file,
      idx: row.idx,
      ctx: row.ctx,
      en: row.en,
      old: row.pl,
      new: newVal,
    };
  }
  saveEdits();
  document.getElementById("editModal").classList.add("hidden");
  renderResults();
});

document.getElementById("btnOpenQueue").addEventListener("click", openQueueModal);

document.getElementById("btnClearQueue").addEventListener("click", () => {
  if (!Object.keys(state.edits).length) return;
  if (!confirm("Czy na pewno usunąć wszystkie lokalne poprawki z listy?")) return;
  state.edits = {};
  saveEdits();
  openQueueModal();
  renderResults();
});

document.getElementById("btnCopyIssue").addEventListener("click", async () => {
  const { body } = buildIssuePayload();
  await navigator.clipboard.writeText(body);
  alert("Skopiowano treść zgłoszenia do schowka!");
});

document.getElementById("btnDownloadJson").addEventListener("click", () => {
  const { patchObj } = buildIssuePayload();
  const blob = new Blob([JSON.stringify(patchObj, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "kenzan_pl_poprawki.json";
  a.click();
});

document.getElementById("btnSubmitGithub").addEventListener("click", async () => {
  const { title, body } = buildIssuePayload();
  const baseUrl = `https://github.com/${REPO_SLUG}/issues/new`;
  const fullUrl = `${baseUrl}?title=${encodeURIComponent(title)}&body=${encodeURIComponent(body)}`;

  if (fullUrl.length <= 7200) {
    window.open(fullUrl, "_blank", "noopener");
  } else {
    try { await navigator.clipboard.writeText(body); } catch {}
    document.getElementById("issueBodyPreview").value = body;
    document.getElementById("copyFallback").classList.remove("hidden");
    window.open(`${baseUrl}?title=${encodeURIComponent(title)}`, "_blank", "noopener");
  }
});

init();
