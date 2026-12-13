/* Jean Love Wowo · AI Text Detector */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const state = {
    file: null,
    result: null,
    config: null,
    history: [],
    loadingTimer: null,
  };

  // ------------------------------------------------------------------
  // Utilitas
  // ------------------------------------------------------------------

  const escapeHtml = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));

  const formatBytes = (bytes) => {
    if (!bytes) return "0 B";
    const units = ["B", "KB", "MB", "GB"];
    const i = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
    return `${(bytes / 1024 ** i).toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
  };

  const clamp = (value, lo, hi) => Math.max(lo, Math.min(hi, value));

  const severity = (score, low, high) =>
    score < low ? "human" : score <= high ? "mixed" : "ai";

  function animateNumber(el, target, duration = 800, suffix = "") {
    const start = performance.now();
    const step = (now) => {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      el.textContent = Math.round(target * eased) + suffix;
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  // ------------------------------------------------------------------
  // Konfigurasi
  // ------------------------------------------------------------------

  async function loadConfig() {
    try {
      const res = await fetch("/api/config");
      if (res.ok) state.config = await res.json();
    } catch {
      state.config = null;
    }
    renderConfig();
  }

  function renderConfig() {
    const available = Boolean(state.config?.llm_available);
    const badge = $("#llm-badge");
    badge.textContent = available ? "Resa AI aktif" : "Mode heuristik";
    badge.className = "status " + (available ? "is-on" : "is-off");

    const toggle = $("#use-llm");
    toggle.disabled = !available;
    toggle.checked = available;

    $("#key-status").textContent = available
      ? "API key sudah dikonfigurasi di server."
      : "Belum ada API key. Masukkan key Resa AI untuk mengaktifkan analisis LLM.";
  }

  // ------------------------------------------------------------------
  // Input
  // ------------------------------------------------------------------

  function setFile(file) {
    const maxBytes = (state.config?.max_upload_mb || 10) * 1024 * 1024;
    if (file.size > maxBytes) {
      showError(`File terlalu besar (${formatBytes(file.size)}). Maks ${state.config?.max_upload_mb || 10} MB.`);
      return;
    }
    state.file = file;
    const chip = $("#file-chip");
    chip.classList.remove("hidden");
    chip.innerHTML = `
      <div class="file-info">
        <svg class="icon" aria-hidden="true"><use href="#i-file-text"/></svg>
        <span class="file-name">${escapeHtml(file.name)}</span>
        <span class="file-size">${formatBytes(file.size)}</span>
      </div>
      <button type="button" id="btn-remove-file" title="Hapus file" aria-label="Hapus file">
        <svg class="icon" aria-hidden="true"><use href="#i-x"/></svg>
      </button>
    `;
    $("#btn-remove-file").addEventListener("click", clearFile);
    updateMeta();
  }

  function clearFile() {
    state.file = null;
    $("#file-input").value = "";
    $("#file-chip").classList.add("hidden");
    $("#file-chip").innerHTML = "";
    updateMeta();
  }

  function updateMeta() {
    const text = $("#text-input").value;
    const meta = $("#input-meta");
    if (state.file) {
      meta.textContent = `${state.file.name} · ${formatBytes(state.file.size)} · siap dianalisis`;
    } else if (text.trim()) {
      const words = (text.match(/\S+/g) || []).length;
      meta.textContent = `${text.length.toLocaleString("id-ID")} karakter · ${words.toLocaleString("id-ID")} kata`;
    } else {
      meta.textContent = "Belum ada teks.";
    }
    $("#btn-analyze").disabled = !(state.file || text.trim().length >= 20);
  }

  // ------------------------------------------------------------------
  // Analisis (job async + polling)
  // ------------------------------------------------------------------

  const LOADING_STEPS = [
    ["Mengekstrak teks…", "Membaca file dan membersihkan format."],
    ["Menghitung fitur gaya…", "Burstiness, repetisi, transisi, dan frasa AI-slop."],
    ["Memanggil Resa AI…", "Menilai tiap kalimat dan atribusi model."],
    ["Menyusun laporan…", "Menggabungkan sinyal heuristik dan LLM."],
  ];

  const JOB_POLL_MS = 1200;
  const JOB_TIMEOUT_MS = 10 * 60 * 1000;

  function setLoading(active) {
    const box = $("#loading");
    if (state.loadingTimer) {
      clearInterval(state.loadingTimer);
      state.loadingTimer = null;
    }
    if (!active) {
      box.classList.add("hidden");
      return;
    }
    box.classList.remove("hidden");
    $("#error-box").classList.add("hidden");
    let i = 0;
    const render = () => {
      $("#loading-title").textContent = LOADING_STEPS[i][0];
      $("#loading-sub").textContent = LOADING_STEPS[i][1];
    };
    render();
    state.loadingTimer = setInterval(() => {
      i = Math.min(i + 1, LOADING_STEPS.length - 1);
      render();
    }, 1800);
  }

  async function pollJob(jobId) {
    const started = Date.now();
    for (;;) {
      const res = await fetch(`/api/jobs/${jobId}`);
      const data = await res.json().catch(() => null);
      if (!res.ok) throw new Error(data?.detail || `Server error (${res.status})`);
      if (data.status === "done") return data.result;
      if (data.status === "error") throw new Error(data.error || "Analisis gagal.");
      if (Date.now() - started > JOB_TIMEOUT_MS) {
        throw new Error("Analisis melebihi 10 menit. Coba dokumen yang lebih pendek.");
      }
      await new Promise((resolve) => setTimeout(resolve, JOB_POLL_MS));
    }
  }

  async function analyze() {
    const text = $("#text-input").value;
    if (!state.file && text.trim().length < 20) return;

    const form = new FormData();
    if (state.file) form.append("file", state.file);
    else form.append("text", text);
    form.append("sensitivity", $("#sensitivity").value);
    form.append("use_llm", $("#use-llm").checked ? "true" : "false");

    $("#btn-analyze").disabled = true;
    setLoading(true);
    try {
      const res = await fetch("/api/jobs", { method: "POST", body: form });
      const created = await res.json().catch(() => null);
      if (!res.ok) throw new Error(created?.detail || `Server error (${res.status})`);
      const data = await pollJob(created.job_id);
      state.result = data;
      pushHistory(data);
      renderResult(data);
      $("#results").scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
      showError(err.message || String(err));
    } finally {
      setLoading(false);
      updateMeta();
    }
  }

  function showError(message) {
    const box = $("#error-box");
    box.innerHTML = `<strong>Gagal:</strong> ${escapeHtml(message)}`;
    box.classList.remove("hidden");
    box.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  // ------------------------------------------------------------------
  // Render hasil
  // ------------------------------------------------------------------

  const STAT_LABELS = {
    characters: "Karakter",
    words: "Kata",
    sentences: "Kalimat",
    paragraphs: "Paragraf",
    avg_sentence_words: "Rata-rata kata/kalimat",
    sentence_stdev: "Std. deviasi panjang",
    burstiness: "Burstiness",
    unique_words: "Kata unik",
    ttr: "Type-token ratio",
    transition_density: "Transisi /100 kata",
    contractions_per_100w: "Kontraksi /100 kata",
    em_dashes: "Em dash",
    slop_hits: "Frasa slop",
    slop_weight: "Bobot slop",
  };

  const CONFIDENCE_LABEL = { rendah: "Keyakinan rendah", sedang: "Keyakinan sedang", tinggi: "Keyakinan tinggi" };

  function renderResult(r) {
    const doc = r.document;
    const verdict = doc.verdict;
    const low = verdict.low;
    const high = verdict.high;
    const score = doc.overall_ai;

    $("#results").classList.remove("hidden");
    $("#error-box").classList.add("hidden");

    animateNumber($("#score-value"), score);
    const fill = $("#meter-fill");
    fill.className = severity(score, low, high);
    fill.style.width = "0%";
    requestAnimationFrame(() => { fill.style.width = `${clamp(score, 0, 100)}%`; });
    $("#tick-low").style.left = `${low}%`;
    $("#tick-high").style.left = `${high}%`;

    const verdictEl = $("#verdict");
    verdictEl.textContent = verdict.label;
    verdictEl.className = "verdict " + verdict.key;

    const confEl = $("#confidence");
    confEl.textContent = CONFIDENCE_LABEL[doc.confidence] || `Keyakinan ${doc.confidence}`;
    confEl.className = "tag " + (doc.confidence === "rendah" ? "is-warn" : "is-ok");

    $("#overview-sub").textContent =
      `${doc.sentences.toLocaleString("id-ID")} kalimat · ${doc.words.toLocaleString("id-ID")} kata · ` +
      `ambang ${low}% / ${high}% · ` +
      (doc.llm_used ? "LLM + heuristik (Resa AI)" : "heuristik saja");

    const llm = doc.llm_score;
    $("#bar-llm").style.width = `${llm ?? 0}%`;
    $("#val-llm").textContent = llm == null ? "–" : `${llm}%`;
    $("#bar-heur").style.width = `${doc.heuristic_score}%`;
    $("#val-heur").textContent = `${doc.heuristic_score}%`;

    $("#source-meta").innerHTML = `
      <span>Sumber: <b>${escapeHtml(r.source?.name || "teks")}</b></span>
      <span>Karakter: <b>${doc.characters.toLocaleString("id-ID")}</b></span>
      <span>Atribusi: <b>${doc.attribution_source === "llm" ? "LLM" : "heuristik"}</b></span>
    `;

    renderAttribution(r);
    renderSlop(r);
    renderHighlight(r, low, high);
    renderStats(r);
    renderComponents(r);
    renderSentences(r, low, high);
    renderNotes(r);
  }

  function renderAttribution(r) {
    const host = $("#attribution");
    host.innerHTML = "";
    $("#attr-tag").textContent =
      r.document.attribution_source === "llm" ? "spekulatif · LLM" : "spekulatif · heuristik";

    const list = r.model_attribution || [];
    if (!list.length) {
      host.innerHTML = '<p class="empty-note">Tidak ada atribusi yang bisa ditampilkan.</p>';
      return;
    }

    for (const item of list) {
      const name = String(item.model || "");
      const human = /human|manusia/i.test(name);
      const uncertain = /uncertain|tidak dapat/i.test(name);
      const pct = Math.round(clamp(Number(item.confidence) || 0, 0, 1) * 100);
      const row = document.createElement("div");
      row.className = "attr-row" + (human ? " attr-human" : "");
      row.innerHTML = `
        <div class="attr-head"><span>${escapeHtml(name)}</span><b>${uncertain ? "–" : `${pct}%`}</b></div>
        <div class="bar"><i style="width:${uncertain ? 0 : Math.max(2, pct)}%"></i></div>
        ${item.evidence ? `<small>${escapeHtml(item.evidence)}</small>` : ""}
      `;
      host.appendChild(row);
    }
    const note = document.createElement("p");
    note.className = "attr-note";
    note.textContent =
      "Identifikasi model tidak bisa pasti; confidence dibatasi 60% dan hanya menunjukkan kemiripan gaya.";
    host.appendChild(note);
  }

  function renderSlop(r) {
    const host = $("#slop-list");
    host.innerHTML = "";
    const slop = r.slop || [];
    if (!slop.length) {
      host.innerHTML = '<p class="empty-note">Tidak ada frasa AI-slop yang cocok dengan leksikon.</p>';
      return;
    }
    for (const item of slop) {
      const chip = document.createElement("span");
      chip.className = "chip";
      chip.title = item.reason || "";
      chip.innerHTML = `<b>${escapeHtml(item.term)}</b><span>×${item.count}</span>`;
      host.appendChild(chip);
    }
  }

  function renderHighlight(r, low, high) {
    const text = r.text || "";
    const sentences = [...(r.sentences || [])].sort((a, b) => a.start - b.start);
    const slop = [...(r.slop_spans || [])].sort((a, b) => a.start - b.start);
    const parts = [];
    let cursor = 0;

    for (const s of sentences) {
      if (s.start < cursor) continue;
      if (s.start > cursor) parts.push(escapeHtml(text.slice(cursor, s.start)));

      const inside = slop.filter((m) => m.start >= s.start && m.end <= s.end);
      let innerCursor = s.start;
      const inner = [];
      for (const m of inside) {
        if (m.start < innerCursor) continue;
        inner.push(escapeHtml(text.slice(innerCursor, m.start)));
        inner.push(
          `<mark class="slop-term" title="${escapeHtml(`${m.term} · ${m.reason}`)}">` +
          `${escapeHtml(text.slice(m.start, m.end))}</mark>`
        );
        innerCursor = m.end;
      }
      inner.push(escapeHtml(text.slice(innerCursor, s.end)));

      const cls = severity(s.ai, low, high);
      parts.push(
        `<span class="hl ${cls}" title="${escapeHtml(`Skor AI ${s.ai}% · ${s.reason}`)}">` +
        `${inner.join("")}</span>`
      );
      cursor = s.end;
    }
    parts.push(escapeHtml(text.slice(cursor)));
    $("#highlight").innerHTML = parts.join("");
  }

  function renderStats(r) {
    const host = $("#stats");
    host.innerHTML = "";
    for (const [key, label] of Object.entries(STAT_LABELS)) {
      const value = r.stats?.[key];
      if (value === undefined) continue;
      const div = document.createElement("div");
      div.className = "stat";
      div.innerHTML = `<span>${escapeHtml(label)}</span><b>${escapeHtml(value)}</b>`;
      host.appendChild(div);
    }
  }

  function renderComponents(r) {
    const host = $("#components");
    host.innerHTML = "";
    const entries = Object.entries(r.components || {}).sort((a, b) => b[1].weight - a[1].weight);
    for (const [, comp] of entries) {
      const div = document.createElement("div");
      div.innerHTML = `
        <div class="comp-head">
          <span>${escapeHtml(comp.label)}<small>bobot ${Math.round(comp.weight * 100)}%</small></span>
          <b>${comp.score}%</b>
        </div>
        <div class="comp-bar"><i style="width:${clamp(comp.score, 0, 100)}%"></i></div>
        <div class="comp-detail">${escapeHtml(comp.detail)}</div>
      `;
      host.appendChild(div);
    }
  }

  function renderSentences(r, low, high) {
    const host = $("#sentences");
    host.innerHTML = "";
    for (const s of r.sentences || []) {
      const cls = severity(s.ai, low, high);
      const row = document.createElement("div");
      row.className = "sentence-row";
      row.dataset.search = `${s.text} ${s.reason}`.toLowerCase();
      row.innerHTML = `
        <div class="sentence-score ${cls}">${Math.round(s.ai)}</div>
        <div class="sentence-body">
          <p>${escapeHtml(s.text)}</p>
          <small>${escapeHtml(s.reason)} · ${s.source === "llm+heuristik" ? "LLM + heuristik" : "heuristik"}</small>
        </div>
      `;
      host.appendChild(row);
    }
    $("#sentence-filter").value = "";
  }

  function renderNotes(r) {
    const notesCard = $("#notes-card");
    const notes = r.style_notes || [];
    $("#style-notes").innerHTML = notes.map((n) => `<li>${escapeHtml(n)}</li>`).join("");
    notesCard.classList.toggle("hidden", !notes.length);

    const warnCard = $("#warnings-card");
    const warnings = r.warnings || [];
    $("#warnings").innerHTML = warnings.map((w) => `<li>${escapeHtml(w)}</li>`).join("");
    warnCard.classList.toggle("hidden", !warnings.length);
  }

  // ------------------------------------------------------------------
  // Riwayat sesi
  // ------------------------------------------------------------------

  function pushHistory(result) {
    state.history.unshift({
      time: new Date(),
      name: result.source?.name || "Teks",
      score: result.document.overall_ai,
      verdict: result.document.verdict.key,
      result,
    });
    state.history = state.history.slice(0, 5);
    renderHistory();
  }

  function renderHistory() {
    const card = $("#history-card");
    const host = $("#history");
    host.innerHTML = "";
    card.classList.toggle("hidden", !state.history.length);
    for (const item of state.history) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "history-item";
      btn.innerHTML = `
        <span class="h-score ${item.verdict}">${item.score}%</span>
        <span class="h-name">${escapeHtml(item.name)}</span>
        <span class="h-time">${item.time.toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" })}</span>
      `;
      btn.addEventListener("click", () => {
        state.result = item.result;
        renderResult(item.result);
        $("#results").scrollIntoView({ behavior: "smooth", block: "start" });
      });
      host.appendChild(btn);
    }
  }

  // ------------------------------------------------------------------
  // Pengaturan
  // ------------------------------------------------------------------

  function openSettings() {
    $("#api-key-input").value = "";
    $("#settings-modal").classList.remove("hidden");
    $("#api-key-input").focus();
  }

  function closeSettings() {
    $("#settings-modal").classList.add("hidden");
  }

  async function saveKey() {
    const key = $("#api-key-input").value.trim();
    if (!key) {
      $("#key-status").textContent = "Masukkan API key dulu.";
      return;
    }
    try {
      const res = await fetch("/api/key", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ api_key: key }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Gagal menyimpan key.");
      $("#api-key-input").value = "";
      if (!state.config) state.config = {};
      state.config.llm_available = true;
      renderConfig();
      $("#key-status").textContent = "Key tersimpan di memori server untuk sesi ini.";
      closeSettings();
    } catch (err) {
      $("#key-status").textContent = err.message || String(err);
    }
  }

  // ------------------------------------------------------------------
  // Export, PDF, reset
  // ------------------------------------------------------------------

  const timestamp = () =>
    new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-");

  function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function exportJson() {
    if (!state.result) return;
    const blob = new Blob([JSON.stringify(state.result, null, 2)], { type: "application/json" });
    downloadBlob(blob, `jean-love-wowo-${timestamp()}.json`);
  }

  async function downloadPdf() {
    if (!state.result) return;
    const btn = $("#btn-pdf");
    const original = btn.innerHTML;
    btn.disabled = true;
    btn.textContent = "Membuat PDF…";
    try {
      const res = await fetch("/api/report/pdf", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(state.result),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        throw new Error(data?.detail || `Server error (${res.status})`);
      }
      const blob = await res.blob();
      downloadBlob(blob, `jean-love-wowo-${timestamp()}.pdf`);
    } catch (err) {
      showError(err.message || String(err));
    } finally {
      btn.disabled = false;
      btn.innerHTML = original;
    }
  }

  function resetAll() {
    clearFile();
    $("#text-input").value = "";
    $("#results").classList.add("hidden");
    $("#error-box").classList.add("hidden");
    updateMeta();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // ------------------------------------------------------------------
  // Binding
  // ------------------------------------------------------------------

  function bind() {
    $$(".tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        const name = tab.dataset.tab;
        $$(".tab").forEach((t) => t.classList.toggle("is-active", t === tab));
        $("#panel-upload").classList.toggle("is-active", name === "upload");
        $("#panel-paste").classList.toggle("is-active", name === "paste");
      });
    });

    const dropzone = $("#dropzone");
    ["dragenter", "dragover"].forEach((ev) =>
      dropzone.addEventListener(ev, (e) => {
        e.preventDefault();
        dropzone.classList.add("dragover");
      })
    );
    ["dragleave", "drop"].forEach((ev) =>
      dropzone.addEventListener(ev, (e) => {
        e.preventDefault();
        dropzone.classList.remove("dragover");
      })
    );
    dropzone.addEventListener("drop", (e) => {
      const file = e.dataTransfer?.files?.[0];
      if (file) setFile(file);
    });
    $("#file-input").addEventListener("change", (e) => {
      const file = e.target.files?.[0];
      if (file) setFile(file);
    });

    $("#text-input").addEventListener("input", updateMeta);
    $("#sensitivity").addEventListener("input", (e) => {
      $("#sens-value").textContent = e.target.value;
    });
    $("#btn-analyze").addEventListener("click", analyze);

    $("#btn-settings").addEventListener("click", openSettings);
    $("#btn-close-settings").addEventListener("click", closeSettings);
    $("#btn-save-key").addEventListener("click", saveKey);
    $("#settings-modal").addEventListener("click", (e) => {
      if (e.target === $("#settings-modal")) closeSettings();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeSettings();
    });

    $("#btn-pdf").addEventListener("click", downloadPdf);
    $("#btn-export").addEventListener("click", exportJson);
    $("#btn-print").addEventListener("click", () => window.print());
    $("#btn-reset").addEventListener("click", resetAll);
    $("#btn-clear-history").addEventListener("click", () => {
      state.history = [];
      renderHistory();
    });

    $("#sentence-filter").addEventListener("input", (e) => {
      const q = e.target.value.trim().toLowerCase();
      $$("#sentences .sentence-row").forEach((row) => {
        row.classList.toggle("hidden", q.length > 0 && !row.dataset.search.includes(q));
      });
    });
  }

  // ------------------------------------------------------------------
  // Start
  // ------------------------------------------------------------------

  $("#year").textContent = String(new Date().getFullYear());
  bind();
  updateMeta();
  loadConfig();
})();
