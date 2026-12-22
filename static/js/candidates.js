"use strict";
(async () => {
  const { api, esc, toast, scoreBar, rankBadge, statusPill, chips, empty } = App;
  const $ = (id) => document.getElementById(id);
  let rows = [];
  try { rows = (await api("/api/candidates")).candidates; }
  catch (e) { toast(e.message, "danger"); return; }

  const jobs = [...new Map(rows.map((r) => [r.screening_id, r.job_title])).entries()];
  $("jobFilter").innerHTML += jobs.map(([id, t]) => `<option value="${esc(id)}">${esc(t)}</option>`).join("");

  function render() {
    const q = $("search").value.trim().toLowerCase(), job = $("jobFilter").value, sh = $("shortFilter").value, min = Number($("minScore").value);
    const list = rows.filter((r) => r.status === "processed" &&
      (!q || [r.name, r.email, r.filename].some((v) => (v || "").toLowerCase().includes(q))) &&
      (!job || r.screening_id === job) && (sh === "" || String(+r.shortlisted) === sh) &&
      (min === 0 || (r.match_score ?? -1) >= min));
    const wrap = $("candTable");
    $("countText").textContent = `${list.length} candidate${list.length === 1 ? "" : "s"}`;
    if (!rows.length) { wrap.innerHTML = empty("people", "No candidates yet", "Candidates appear here after a screening completes.", '<a href="/screening/new" class="btn btn-primary btn-sm">New Screening</a>'); return; }
    if (!list.length) { wrap.innerHTML = empty("search", "No matches", "No candidates match the filters."); return; }
    wrap.innerHTML = `<table class="table table-x"><thead><tr><th>Rank</th><th>Candidate</th><th>Job</th><th>Email</th><th>Phone</th><th>Match score</th><th>Matching skills</th><th>Status</th></tr></thead><tbody>
      ${list.map((r) => `<tr>
        <td>${rankBadge(r.rank)}</td>
        <td><a class="cand-name" href="/candidates/${esc(r.id)}">${esc(r.name || "Name not found")}</a><div class="small-muted">${esc(r.filename)}</div></td>
        <td><a href="/screenings/${esc(r.screening_id)}">${esc(r.job_title)}</a></td>
        <td class="small">${esc(r.email) || '<span class="small-muted">—</span>'}</td>
        <td class="small text-nowrap">${esc(r.phone) || '<span class="small-muted">—</span>'}</td>
        <td>${scoreBar(r.match_score)}</td>
        <td style="min-width:160px">${chips(r.matched_skills, "chip-ok", 4)}</td>
        <td>${statusPill(r.shortlisted ? "shortlisted" : "not_shortlisted")}</td></tr>`).join("")}
      </tbody></table>`;
  }
  ["search"].forEach((id) => $(id).addEventListener("input", App.debounce(render, 120)));
  ["jobFilter", "shortFilter", "minScore"].forEach((id) => $(id).addEventListener("change", render));
  render();
})();
