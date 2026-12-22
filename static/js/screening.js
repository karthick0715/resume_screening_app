/* New Resume Screening workflow. */
"use strict";
(() => {
  const { api, upload, esc, toast, confirm, fmtBytes, fileIcon } = App;
  const $ = (id) => document.getElementById(id);
  const DRAFT_KEY = "rs_draft_id", TITLE_KEY = "rs_title", JD_KEY = "rs_jd", TOPN_KEY = "rs_topn";

  let limits = { allowed_extensions: ["docx", "pdf", "txt"], max_file_size_mb: 10, max_request_size_mb: 60, max_resumes: 500, min_jd_words: 30, default_top_n: 10 };
  let draftId = sessionStorage.getItem(DRAFT_KEY);
  let files = [];          // {key, name, size, ext, status, message, id, file}
  let jdValid = false;
  let uploading = false;
  let seq = 0;

  // ------------------------------------------------------------ init
  async function init() {
    try { limits = await api("/api/limits"); } catch (_) { /* defaults */ }
    $("limitsText").textContent = `${limits.allowed_extensions.map((e) => e.toUpperCase()).join(", ")} · up to ${limits.max_file_size_mb} MB each · up to ${limits.max_resumes} resumes per screening.`;
    if (!("webkitdirectory" in document.createElement("input"))) $("folderLabel").classList.add("d-none");

    $("jobTitle").value = sessionStorage.getItem(TITLE_KEY) || "";
    $("jdText").value = sessionStorage.getItem(JD_KEY) || "";
    updateWordCount();
    const savedTopN = sessionStorage.getItem(TOPN_KEY) || String(limits.default_top_n);
    const preset = document.querySelector(`input[name=topn][value="${savedTopN}"]`);
    if (preset) preset.checked = true;
    else { $("topnCustom").checked = true; $("customN").value = savedTopN; $("customWrap").classList.remove("d-none"); }

    if (draftId) await restoreDraft();
    render();
  }

  async function restoreDraft() {
    try {
      const s = await api(`/api/screenings/${draftId}`);
      if (s.status !== "draft") { clearDraft(); return; }
      const r = await api(`/api/screenings/${draftId}/resumes`);
      files = r.resumes.map((x) => ({ key: "srv:" + x.id, name: x.filename, size: x.size_bytes, ext: ext(x.filename), status: "uploaded", id: x.id }));
    } catch (_) { clearDraft(); }
  }
  function clearDraft() { draftId = null; sessionStorage.removeItem(DRAFT_KEY); files = []; }

  // ------------------------------------------------------------ JD
  const ext = (n) => (n.split(".").pop() || "").toLowerCase();
  function words(t) { return (t.trim().match(/\S+/g) || []).length; }
  function updateWordCount() { $("jdCount").textContent = `${words($("jdText").value)} words`; }

  $("jdText").addEventListener("input", App.debounce(() => {
    jdValid = false; updateWordCount(); sessionStorage.setItem(JD_KEY, $("jdText").value); render();
  }, 150));
  $("jobTitle").addEventListener("input", () => { sessionStorage.setItem(TITLE_KEY, $("jobTitle").value); render(); });

  $("jdFile").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    e.target.value = "";
    if (!f) return;
    if (!limits.allowed_extensions.includes(ext(f.name))) { toast("The Job Description must be a TXT, PDF or DOCX file.", "danger"); return; }
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await api("/api/jd/extract", { method: "POST", form: fd });
      if ($("jdText").value.trim() && !(await confirm({ title: "Replace the current text?", text: "The text from the uploaded file will replace what is in the editor.", ok: "Replace", danger: false }))) return;
      $("jdText").value = r.text;
      sessionStorage.setItem(JD_KEY, r.text);
      if (!$("jobTitle").value.trim()) {
        const m = r.text.match(/^\s*#*\s*\**\s*(?:job\s+)?title\s*\**\s*:\s*\**\s*(.+)$/im);
        if (m) { $("jobTitle").value = m[1].replace(/\*+/g, "").trim().slice(0, 150); sessionStorage.setItem(TITLE_KEY, $("jobTitle").value); }
      }
      updateWordCount(); jdValid = false;
      toast(`Extracted ${r.words} words from ${r.filename}. Review and edit the text if needed.`);
      await validateJd();
    } catch (err) { toast(err.message, "danger"); }
  });

  async function validateJd(showToast = true) {
    const box = $("jdPreview");
    try {
      const r = await api("/api/jd/validate", { method: "POST", json: { jd_text: $("jdText").value } });
      jdValid = true;
      box.innerHTML = `<div class="callout callout-ok mb-3"><i class="bi bi-check-circle"></i><div>Valid Job Description · ${r.word_count} words · ${r.scoreable_sections.length} scored section(s)</div></div>
        <div class="section-block"><h3>Sections detected</h3>${r.sections.map((s) => `
          <div class="mb-2"><span class="chip ${s.scored ? "chip-brand" : "chip-miss"}">${esc(s.label)}${s.scored ? " · scored" : ""}</span>
          <span class="small-muted">${s.words} words</span>
          <div class="small-muted mt-1" style="white-space:pre-wrap">${esc(s.preview.slice(0, 180))}${s.preview.length > 180 ? "…" : ""}</div></div>`).join("")}</div>
        <div class="section-block"><h3>Skills named in the JD (keyword check)</h3>${r.skills.length ? r.skills.map((s) => `<span class="chip chip-brand">${esc(s)}</span>`).join("") : '<span class="small-muted">No skills from the keyword list were found. Ranking is unaffected.</span>'}</div>`;
      if (showToast) toast("Job Description is valid.");
    } catch (err) {
      jdValid = false;
      box.innerHTML = `<div class="callout callout-bad"><i class="bi bi-x-circle"></i><div>${esc(err.message)}</div></div>`;
      if (showToast) toast(err.message, "danger");
    }
    render();
    return jdValid;
  }
  $("validateJd").addEventListener("click", () => validateJd());

  // ------------------------------------------------------------ files
  function addFiles(list) {
    const maxBytes = limits.max_file_size_mb * 1048576;
    const known = new Set(files.filter((f) => f.status !== "rejected").map((f) => `${f.name}|${f.size}`));
    let added = 0, skipped = 0;
    for (const file of list) {
      const name = (file.webkitRelativePath || file.name).split("/").pop();
      if (name.startsWith("~$") || name.startsWith(".")) { skipped++; continue; }
      const e = ext(name);
      const row = { key: "c" + (++seq), name, size: file.size, ext: e, status: "pending", file };
      if (!limits.allowed_extensions.includes(e)) { if (list.length > 1 && file.webkitRelativePath) { skipped++; continue; } row.status = "rejected"; row.message = "Unsupported file type."; }
      else if (file.size === 0) { row.status = "rejected"; row.message = "The file is empty."; }
      else if (file.size > maxBytes) { row.status = "rejected"; row.message = `Larger than ${limits.max_file_size_mb} MB.`; }
      else if (known.has(`${name}|${file.size}`)) { row.status = "duplicate"; row.message = "Already in the list."; }
      else known.add(`${name}|${file.size}`);
      files.push(row); added++;
    }
    if (skipped) toast(`${skipped} file(s) in the folder were skipped (not PDF, DOCX or TXT, or temporary files).`, "info");
    if (added) { render(); uploadQueue(); }
  }

  $("fileInput").addEventListener("change", (e) => { addFiles([...e.target.files]); e.target.value = ""; });
  $("folderInput").addEventListener("change", (e) => { addFiles([...e.target.files]); e.target.value = ""; });

  const dz = $("dropzone");
  dz.addEventListener("click", (e) => { if (e.target === dz || e.target.closest(".title,.hint,i.bi-cloud-arrow-up")) $("fileInput").click(); });
  dz.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("fileInput").click(); } });
  ["dragenter", "dragover"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("drag"); }));
  ["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("drag"); }));
  dz.addEventListener("drop", async (e) => {
    const items = [...(e.dataTransfer.items || [])];
    if (items.length && items[0].webkitGetAsEntry) {
      const entries = items.map((i) => i.webkitGetAsEntry()).filter(Boolean);
      const out = [];
      await Promise.all(entries.map((en) => walk(en, out)));
      addFiles(out);
    } else addFiles([...e.dataTransfer.files]);
  });
  function walk(entry, out) {
    return new Promise((resolve) => {
      if (entry.isFile) entry.file((f) => { out.push(f); resolve(); }, () => resolve());
      else if (entry.isDirectory) {
        const reader = entry.createReader(); const all = [];
        const read = () => reader.readEntries(async (batch) => {
          if (!batch.length) { await Promise.all(all.map((c) => walk(c, out))); resolve(); }
          else { all.push(...batch); read(); }
        }, () => resolve());
        read();
      } else resolve();
    });
  }

  async function ensureDraft() {
    if (draftId) return draftId;
    const r = await api("/api/screenings", { method: "POST", json: {} });
    draftId = r.id; sessionStorage.setItem(DRAFT_KEY, draftId);
    return draftId;
  }

  async function uploadQueue() {
    if (uploading) return;
    uploading = true; render();
    const pending = () => files.filter((f) => f.status === "pending");
    const totalBytes = pending().reduce((a, f) => a + f.size, 0) || 1;
    let doneBytes = 0;
    const wrap = $("uploadProgressWrap"); wrap.classList.remove("d-none");
    const setPct = (p, label) => {
      const pct = Math.min(100, Math.round(p * 100));
      $("uploadProgressBar").style.width = pct + "%"; $("uploadProgressPct").textContent = pct + "%";
      if (label) $("uploadProgressText").textContent = label;
    };
    try {
      await ensureDraft();
      const budget = Math.max(1, (limits.max_request_size_mb - 2)) * 1048576;
      while (pending().length) {
        const batch = []; let bytes = 0;
        for (const f of pending()) {
          if (batch.length && (batch.length >= 10 || bytes + f.size > budget)) break;
          batch.push(f); bytes += f.size;
        }
        batch.forEach((f) => (f.status = "uploading"));
        render();
        const fd = new FormData();
        batch.forEach((f) => fd.append("files", f.file, f.name));
        const uploadedSoFar = files.filter((f) => f.status === "uploaded").length;
        try {
          const res = await upload(`/api/screenings/${draftId}/resumes`, fd,
            (p) => setPct((doneBytes + p * bytes) / totalBytes, `Uploading ${uploadedSoFar + batch.length} of ${uploadedSoFar + pending().length + batch.length}…`));
          res.results.forEach((r, i) => {
            const f = batch[i]; if (!f) return;
            f.status = r.status === "uploaded" ? "uploaded" : r.status === "duplicate" ? "duplicate" : "rejected";
            f.message = r.message || ""; f.id = r.id; delete f.file;
          });
        } catch (err) {
          batch.forEach((f) => { f.status = "rejected"; f.message = err.message; });
          toast(err.message, "danger");
        }
        doneBytes += bytes;
        setPct(doneBytes / totalBytes);
        render();
      }
      const ok = files.filter((f) => f.status === "uploaded").length;
      setPct(1, `Upload complete · ${ok} resume${ok === 1 ? "" : "s"} ready`);
    } catch (err) {
      files.filter((f) => f.status === "uploading" || f.status === "pending").forEach((f) => { f.status = "rejected"; f.message = err.message; });
      toast(err.message, "danger");
    } finally {
      uploading = false; render();
    }
  }

  async function removeFile(key) {
    const f = files.find((x) => x.key === key);
    if (!f || f.status === "uploading") return;
    if (f.status === "uploaded" && f.id) {
      try { await api(`/api/screenings/${draftId}/resumes/${f.id}`, { method: "DELETE" }); }
      catch (err) { toast(err.message, "danger"); return; }
    }
    files = files.filter((x) => x.key !== key);
    render();
  }

  $("fileList").addEventListener("click", (e) => {
    const b = e.target.closest("[data-remove]");
    if (b) removeFile(b.dataset.remove);
  });
  $("clearFailed").addEventListener("click", () => { files = files.filter((f) => !["rejected", "duplicate"].includes(f.status)); render(); });
  $("removeAll").addEventListener("click", async () => {
    if (!(await confirm({ title: "Remove all resumes?", text: "All uploaded resumes will be removed from this screening.", ok: "Remove all" }))) return;
    for (const f of [...files]) await removeFile(f.key);
  });

  // ------------------------------------------------------------ top N
  function topN() {
    const sel = document.querySelector("input[name=topn]:checked");
    if (!sel) return null;
    if (sel.value !== "custom") return parseInt(sel.value, 10);
    const v = Number($("customN").value);
    return Number.isInteger(v) && v >= 1 && v <= 1000 ? v : null;
  }
  $("topnOptions").addEventListener("change", () => {
    const custom = $("topnCustom").checked;
    $("customWrap").classList.toggle("d-none", !custom);
    if (custom) $("customN").focus();
    sessionStorage.setItem(TOPN_KEY, custom ? $("customN").value : document.querySelector("input[name=topn]:checked").value);
    render();
  });
  $("customN").addEventListener("input", () => { sessionStorage.setItem(TOPN_KEY, $("customN").value); render(); });

  // ------------------------------------------------------------ render
  function render() {
    const ok = files.filter((f) => f.status === "uploaded").length;
    const bad = files.filter((f) => ["rejected", "duplicate"].includes(f.status)).length;
    $("sumTotal").textContent = files.filter((f) => ["pending", "uploading", "uploaded"].includes(f.status)).length;
    $("sumOk").textContent = ok; $("sumFailed").textContent = bad;
    $("clearFailed").classList.toggle("d-none", !bad);
    $("removeAll").classList.toggle("d-none", !files.length || uploading);
    const list = $("fileList");
    list.classList.toggle("d-none", !files.length);
    const label = { pending: ["st-muted", "Waiting"], uploading: ["st-run", "Uploading"], uploaded: ["st-ok", "Uploaded"], rejected: ["st-bad", "Rejected"], duplicate: ["st-warn", "Duplicate"] };
    list.innerHTML = files.map((f) => {
      const [cls, txt] = label[f.status] || ["st-muted", f.status];
      return `<div class="file-row">${fileIcon(f.ext)}
        <div class="fname" title="${esc(f.name)}">${esc(f.name)}<div class="fmeta">${fmtBytes(f.size)}${f.message ? " · " + esc(f.message) : ""}</div></div>
        <span class="status ${cls}">${txt}</span>
        <button class="btn btn-sm btn-light" data-remove="${f.key}" ${f.status === "uploading" ? "disabled" : ""} aria-label="Remove ${esc(f.name)}"><i class="bi bi-x-lg"></i></button></div>`;
    }).join("");

    const n = topN();
    const note = $("topnNote");
    if (n && ok && n > ok) {
      note.classList.remove("d-none");
      note.querySelector("div").textContent = `You asked for the top ${n}, but ${ok} resume${ok === 1 ? " is" : "s are"} uploaded. All available candidates will be shown.`;
    } else note.classList.add("d-none");

    const title = $("jobTitle").value.trim();
    const jdWords = words($("jdText").value);
    const missing = [];
    if (!title) missing.push("enter a job title");
    if (jdWords < limits.min_jd_words) missing.push(`add a Job Description (at least ${limits.min_jd_words} words)`);
    if (!ok) missing.push("upload at least one resume");
    if (!n) missing.push("choose the number of candidates");
    if (uploading) missing.push("wait for uploads to finish");
    $("startBtn").disabled = missing.length > 0;
    $("readyText").textContent = missing.length ? "To start: " + missing.join(", ") + "." :
      `${ok} resume${ok === 1 ? "" : "s"} will be ranked against “${title}”; the top ${Math.min(n, ok)} will be shortlisted.`;

    setStep(missing.length === 0 ? 4 : !title || jdWords < limits.min_jd_words ? 1 : !ok ? 2 : 3);
  }

  function setStep(active) {
    document.querySelectorAll("#stepper .s").forEach((el) => {
      const s = +el.dataset.step;
      el.classList.toggle("active", s === active);
      el.classList.toggle("done", s < active);
    });
  }

  // ------------------------------------------------------------ start
  $("startBtn").addEventListener("click", async () => {
    if (!jdValid && !(await validateJd(false))) { toast("Fix the Job Description before starting.", "danger"); $("jdText").focus(); return; }
    const btn = $("startBtn");
    btn.disabled = true; btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Starting…';
    try {
      const r = await api(`/api/screenings/${draftId}/start`, { method: "POST", json: { job_title: $("jobTitle").value.trim(), jd_text: $("jdText").value, top_n: topN() } });
      if (r.message) toast(r.message, "info");
      const sid = draftId;
      [DRAFT_KEY, TITLE_KEY, JD_KEY].forEach((k) => sessionStorage.removeItem(k));
      draftId = null;
      showProgress(sid);
    } catch (err) {
      toast(err.message, "danger");
      btn.innerHTML = '<i class="bi bi-play-fill me-1"></i>Start Screening';
      render();
    }
  });

  function showProgress(sid) {
    $("setupArea").classList.add("d-none");
    $("resetBtn").classList.add("d-none");
    $("progressArea").classList.remove("d-none");
    setStep(5);
    window.scrollTo({ top: 0, behavior: "smooth" });
    const poll = async () => {
      let p;
      try { p = await api(`/api/screenings/${sid}/progress`); }
      catch (err) { $("progressStage").textContent = err.message; setTimeout(poll, 3000); return; }
      $("progressBar").style.width = p.percent + "%";
      $("progressPct").textContent = p.percent + "%";
      $("progressStage").textContent = p.stage || (p.status === "queued" ? "Waiting in queue…" : "");
      $("progressCount").textContent = `${p.done} of ${p.total} resumes analysed`;
      if (p.status === "completed") {
        setStep(6);
        $("progressTitle").textContent = "Screening complete";
        $("progressIcon").className = "bi bi-check2-circle";
        toast("Screening complete. Opening ranked candidates…");
        setTimeout(() => (window.location.href = `/screenings/${sid}`), 900);
      } else if (p.status === "failed") {
        $("progressTitle").textContent = "Screening failed";
        $("progressIcon").className = "bi bi-x-circle";
        const e = $("progressError"); e.classList.remove("d-none");
        e.querySelector("div").innerHTML = `${esc(p.error || "Unknown error.")} <a href="/screening/new">Start a new screening</a>.`;
      } else setTimeout(poll, 1500);
    };
    poll();
  }

  $("resetBtn").addEventListener("click", async () => {
    if (!(await confirm({ title: "Start over?", text: "The Job Description, title and all uploaded resumes in this draft will be cleared.", ok: "Start over" }))) return;
    if (draftId) { try { await api(`/api/screenings/${draftId}`, { method: "DELETE" }); } catch (_) { /* ignore */ } }
    [DRAFT_KEY, TITLE_KEY, JD_KEY, TOPN_KEY].forEach((k) => sessionStorage.removeItem(k));
    window.location.reload();
  });

  init();
})();
