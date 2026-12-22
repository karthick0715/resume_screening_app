"use strict";
(async () => {
  const { api, esc, toast, fmtDate, empty } = App;
  const wrap = document.getElementById("reportsTable");
  let rows;
  try { rows = (await api("/api/screenings")).screenings.filter((r) => r.status === "completed"); }
  catch (e) { toast(e.message, "danger"); return; }
  if (!rows.length) { wrap.innerHTML = empty("file-earmark-bar-graph", "No reports yet", "Reports become available once a screening completes.", '<a href="/screening/new" class="btn btn-primary btn-sm">New Screening</a>'); return; }
  const btn = (id, fmt, icon, label, scope = "shortlist") =>
    `<button class="btn btn-sm btn-light" data-id="${esc(id)}" data-fmt="${fmt}" data-scope="${scope}"><i class="bi bi-${icon} me-1"></i>${label}</button>`;
  wrap.innerHTML = `<table class="table table-x"><thead><tr><th>Job title</th><th>Screened</th><th>Resumes</th><th>Shortlisted</th><th>Shortlist exports</th><th>All candidates</th></tr></thead><tbody>
    ${rows.map((r) => `<tr>
      <td><a class="cand-name" href="/screenings/${esc(r.id)}">${esc(r.job_title)}</a></td>
      <td class="small-muted text-nowrap">${fmtDate(r.completed_at)}</td>
      <td>${r.total_resumes}</td><td>${r.shortlisted ?? 0} <span class="small-muted">(Top ${r.top_n})</span></td>
      <td class="text-nowrap d-flex gap-1 flex-wrap">${btn(r.id, "csv", "filetype-csv", "CSV")}${btn(r.id, "xlsx", "file-earmark-excel", "Excel")}${btn(r.id, "pdf", "file-earmark-pdf", "PDF")}${btn(r.id, "zip", "file-zip", "Resumes ZIP")}</td>
      <td class="text-nowrap">${btn(r.id, "xlsx", "file-earmark-excel", "Excel", "all")}</td></tr>`).join("")}
    </tbody></table>`;
  wrap.addEventListener("click", (e) => {
    const b = e.target.closest("[data-fmt]");
    if (b) App.download(`/api/screenings/${b.dataset.id}/export/${b.dataset.fmt}?scope=${b.dataset.scope}`);
  });
})();
