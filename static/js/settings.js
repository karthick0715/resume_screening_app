"use strict";
(() => {
  const { api, esc, toast } = App;
  const $ = (id) => document.getElementById(id);

  async function load() {
    let d;
    try { d = await api("/api/settings"); } catch (e) { toast(e.message, "danger"); return; }
    $("defaultTopN").value = d.default_top_n;
    const s = d.system;
    $("modelStatus").innerHTML = s.embedding_model_loaded
      ? `<span class="status st-ok">Loaded</span> <span class="small-muted ms-1">on ${esc(s.device)}</span>`
      : `<span class="status st-muted">Not loaded yet</span> <span class="small-muted ms-1">loads on first screening</span>`;
    const rows = [
      ["Embedding model (EMBEDDING_MODEL)", s.embedding_model],
      ["Device (DEVICE)", s.device],
      ["Chunk size (words)", s.chunk_words],
      ["Name extraction NER (ENABLE_NER)", s.ner_enabled ? `On · ${s.ner_model}${s.ner_available ? "" : " (failed to load, using header fallback)"}` : "Off · header-line fallback"],
      ["Allowed file types", s.allowed_extensions.join(", ").toUpperCase()],
      ["Max file size (MAX_FILE_SIZE_MB)", s.max_file_size_mb + " MB"],
      ["Max upload request (MAX_REQUEST_SIZE_MB)", s.max_request_size_mb + " MB"],
      ["Max resumes per screening", s.max_resumes_per_screening],
      ["Minimum JD length", s.min_jd_words + " words"],
      ["Login required (APP_PASSWORD)", s.auth_enabled ? "Yes" : "No — set APP_PASSWORD before sharing a public URL"],
    ];
    $("sysTable").innerHTML = `<tbody>${rows.map(([k, v]) => `<tr><td class="small-muted">${esc(k)}</td><td class="fw-medium">${esc(v)}</td></tr>`).join("")}</tbody>`;
    return d;
  }

  $("saveDefaults").addEventListener("click", async () => {
    try { const r = await api("/api/settings", { method: "PUT", json: { default_top_n: Number($("defaultTopN").value) } }); toast(`Default set to Top ${r.default_top_n}.`); }
    catch (e) { toast(e.message, "danger"); }
  });

  $("warmup").addEventListener("click", async () => {
    const b = $("warmup");
    b.disabled = true; b.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Loading…';
    try {
      const r = await api("/api/model/warmup", { method: "POST", json: {} });
      if (r.status === "loaded") { toast("The model is already loaded."); }
      else {
        const poll = async () => { const d = await load(); if (d && d.system.embedding_model_loaded) { toast("Model loaded."); b.disabled = false; b.innerHTML = '<i class="bi bi-lightning-charge me-1"></i>Load model now'; } else setTimeout(poll, 3000); };
        setTimeout(poll, 3000); return;
      }
    } catch (e) { toast(e.message, "danger"); }
    b.disabled = false; b.innerHTML = '<i class="bi bi-lightning-charge me-1"></i>Load model now';
  });
  load();
})();
