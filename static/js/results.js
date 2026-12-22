/* Ranked candidate results for one screening. */
"use strict";
(() => {
  const { api, esc, toast, fmtDate, scoreBar, chips, rankBadge, empty, statusPill } = App;
  const $ = (id) => document.getElementById(id);
  const sid = $("resultsRoot").dataset.screeningId;
  let data = null, scope = "shortlist", sortKey = "rank", sortDir = 1;

  async function load() {
    try { data = await api(`/api/screenings/${sid}/results?scope=${scope}`); }
    catch (e) { toast(e.message, "danger"); $("tableWrap").innerHTML = empty("exclamation-triangle", "Could not load results", e.message); return; }
    const s = data.screening;
    $("resTitle").textContent = s.job_title || "Untitled screening";
    $("resSub").textContent = `${s.status === "completed" ? "Screened " + fmtDate(s.completed_at) : "Created " + fmtDate(s.created_at)} · Top ${s.top_n} requested`;
    document.title = `${s.job_title} · Results`;
    for (const k of ["total", "processed", "shortlisted", "failed"]) document.querySelector(`[data-sum="${k}"]`).textContent = data.summary[k];

    const sel = $("topNSelect");
    if ([...sel.options].some((o) => o.value === String(s.top_n))) { sel.value = String(s.top_n); $("topNCustom").classList.add("d-none"); $("topNApply").classList.add("d-none"); }
    else { sel.value = "custom"; $("topNCustom").value = s.top_n; $("topNCustom").classList.remove("d-none"); $("topNApply").classList.remove("d-none"); }

    $("exportBtn").disabled = s.status !== "completed";
    banner(s);
    const msg = $("resultMessage");
    if (data.message && scope === "shortlist") { msg.classList.remove("d-none"); msg.querySelector("div").textContent = data.message; }
    else msg.classList.add("d-none");
    renderTable();
    renderFailed();
  }

  function banner(s) {
    const b = $("statusBanner");
    if (s.status === "queued" || s.status === "running") {
      b.innerHTML = `<div class="callout callout-info mb-3"><span class="spinner-border spinner-border-sm mt-1"></span><div><b>Screening in progress.</b> ${esc(s.stage || "")} (${s.progress_done}/${s.progress_total}). This page refreshes automatically.</div></div>`;
      setTimeout(load, 2500);
    } else if (s.status === "failed") {
      b.innerHTML = `<div class="callout callout-bad mb-3"><i class="bi bi-x-circle"></i><div><b>Screening failed.</b> ${esc(s.error)}</div></div>`;
    } else b.innerHTML = "";
  }

  function filtered() {
    const q = $("search").value.trim().toLowerCase();
    const min = Number($("minScore").value);
    let rows = data.candidates.filter((c) =>
      (!q || c.name.toLowerCase().includes(q) || c.filename.toLowerCase().includes(q)) &&
      (min === 0 || (c.match_score ?? -1) >= min));
    rows.sort((a, b) => {
      let x = a[sortKey], y = b[sortKey];
      if (sortKey === "name") { x = (x || a.filename).toLowerCase(); y = (y || b.filename).toLowerCase(); }
      if (x == null) return 1; if (y == null) return -1;
      return (x > y ? 1 : x < y ? -1 : 0) * sortDir;
    });
    return rows;
  }

  function sortIcon(k) { return sortKey === k ? `<i class="bi bi-caret-${sortDir === 1 ? "up" : "down"}-fill ms-1"></i>` : ""; }

  function renderTable() {
    const wrap = $("tableWrap");
    if (!data.candidates.length) {
      const s = data.screening;
      wrap.innerHTML = s.status === "completed"
        ? empty("people", "No candidates to show", "None of the uploaded resumes could be processed. See the list below for the reasons.")
        : empty("hourglass-split", "Results will appear here", "The screening has not finished yet.");
      $("countText").textContent = "";
      return;
    }
    const rows = filtered();
    $("countText").textContent = `Showing ${rows.length} of ${data.candidates.length}`;
    if (!rows.length) { wrap.innerHTML = empty("search", "No matches", "No candidates match the current search or score filter."); return; }
    wrap.innerHTML = `<table class="table table-x"><thead><tr>
        <th class="sortable" data-sort="rank">Rank${sortIcon("rank")}</th>
        <th class="sortable" data-sort="name">Candidate${sortIcon("name")}</th>
        <th>Resume file</th><th>Email</th><th>Phone</th>
        <th class="sortable" data-sort="match_score">Match score${sortIcon("match_score")}</th>
        <th>Matching skills</th><th>Missing / unmatched skills</th><th>Status</th><th class="text-end">Resume</th>
      </tr></thead><tbody>${rows.map(row).join("")}</tbody></table>`;
  }

  function row(c) {
    return `<tr>
      <td>${rankBadge(c.rank)}</td>
      <td><a class="cand-name" href="/candidates/${esc(c.id)}">${esc(c.name || "Name not found")}</a></td>
      <td class="small-muted" style="max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(c.filename)}">${esc(c.filename)}</td>
      <td class="small">${c.email ? `<a href="mailto:${esc(c.email)}">${esc(c.email)}</a>` : '<span class="small-muted">Not found</span>'}</td>
      <td class="small text-nowrap">${c.phone ? esc(c.phone) : '<span class="small-muted">Not found</span>'}</td>
      <td title="Raw similarity: ${c.raw_score ?? "—"}">${scoreBar(c.match_score)}</td>
      <td style="min-width:180px">${chips(c.matched_skills, "chip-ok", 5)}</td>
      <td style="min-width:180px">${chips(c.missing_skills, "chip-miss", 5)}</td>
      <td>${statusPill(c.shortlisted ? "shortlisted" : "not_shortlisted")}</td>
      <td class="text-end text-nowrap">
        <button class="btn btn-sm btn-light" data-view="${esc(c.id)}" data-name="${esc(c.filename)}" data-ext="${esc(c.ext)}" title="View original resume"><i class="bi bi-eye"></i></button>
        <a class="btn btn-sm btn-light" href="/candidates/${esc(c.id)}" title="Candidate profile"><i class="bi bi-person-lines-fill"></i></a>
        <a class="btn btn-sm btn-light" href="/api/candidates/${esc(c.id)}/file?download=1" title="Download resume"><i class="bi bi-download"></i></a>
      </td></tr>`;
  }

  function renderFailed() {
    const card = $("failedCard");
    if (!data.failed.length) { card.classList.add("d-none"); return; }
    card.classList.remove("d-none");
    $("failedList").innerHTML = data.failed.map((f) => `<div class="file-row px-0"><div class="fi fi-pdf"><i class="bi bi-exclamation-octagon"></i></div>
      <div class="fname">${esc(f.filename)}<div class="fmeta">${esc(f.error)}</div></div></div>`).join("");
  }

  // ---- events
  $("tableWrap").addEventListener("click", (e) => {
    const th = e.target.closest("[data-sort]");
    if (th) { const k = th.dataset.sort; sortDir = sortKey === k ? -sortDir : (k === "match_score" ? -1 : 1); sortKey = k; renderTable(); return; }
    const v = e.target.closest("[data-view]");
    if (v) ResumeViewer.open(v.dataset.view, v.dataset.name, v.dataset.ext);
  });
  $("search").addEventListener("input", App.debounce(renderTable, 120));
  $("minScore").addEventListener("change", renderTable);
  document.querySelectorAll("input[name=scope]").forEach((r) => r.addEventListener("change", (e) => { scope = e.target.value; load(); }));

  async function applyTopN(n) {
    try {
      await api(`/api/screenings/${sid}/top-n`, { method: "PATCH", json: { top_n: n } });
      toast(`Shortlist updated to the top ${n}.`);
      load();
    } catch (e) { toast(e.message, "danger"); }
  }
  $("topNSelect").addEventListener("change", (e) => {
    const custom = e.target.value === "custom";
    $("topNCustom").classList.toggle("d-none", !custom);
    $("topNApply").classList.toggle("d-none", !custom);
    if (custom) $("topNCustom").focus(); else applyTopN(parseInt(e.target.value, 10));
  });
  $("topNApply").addEventListener("click", () => {
    const n = Number($("topNCustom").value);
    if (!Number.isInteger(n) || n < 1 || n > 1000) { toast("Enter a whole number between 1 and 1000.", "danger"); return; }
    applyTopN(n);
  });

  document.querySelectorAll("[data-export]").forEach((a) => a.addEventListener("click", (e) => {
    e.preventDefault();
    const fmt = a.dataset.export, sc = a.dataset.scope || "shortlist";
    App.download(`/api/screenings/${sid}/export/${fmt}?scope=${sc}`);
  }));

  load();
})();
