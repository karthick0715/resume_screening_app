"use strict";
(() => {
  const { api, esc, toast, confirm, fmtDate, statusPill, empty } = App;
  const $ = (id) => document.getElementById(id);
  let rows = [];

  async function load() {
    try { rows = (await api("/api/screenings")).screenings; }
    catch (e) { toast(e.message, "danger"); return; }
    render();
    if (rows.some((r) => r.status === "running" || r.status === "queued")) setTimeout(load, 3000);
  }

  function render() {
    const q = $("search").value.trim().toLowerCase(), st = $("statusFilter").value;
    const list = rows.filter((r) => (!q || (r.job_title || "").toLowerCase().includes(q)) && (!st || r.status === st));
    const wrap = $("historyTable");
    if (!rows.length) { wrap.innerHTML = empty("clock-history", "No screenings yet", "Your screenings will be listed here.", '<a href="/screening/new" class="btn btn-primary btn-sm">New Screening</a>'); return; }
    if (!list.length) { wrap.innerHTML = empty("search", "No matches", "No screenings match the filter."); return; }
    wrap.innerHTML = `<table class="table table-x"><thead><tr><th>Job title</th><th>Date</th><th>Resumes</th><th>Processed</th><th>Unreadable</th><th>Top N</th><th>Shortlisted</th><th>Avg score</th><th>Status</th><th class="text-end">Actions</th></tr></thead><tbody>
      ${list.map((r) => `<tr>
        <td><a class="cand-name" href="/screenings/${esc(r.id)}">${esc(r.job_title || "Untitled")}</a></td>
        <td class="small-muted text-nowrap">${fmtDate(r.completed_at || r.created_at)}</td>
        <td>${r.total_resumes}</td><td>${r.processed ?? 0}</td><td>${r.failed ?? 0}</td><td>${r.top_n}</td><td>${r.shortlisted ?? 0}</td>
        <td>${r.avg_score == null ? "—" : r.avg_score.toFixed(1)}</td>
        <td>${statusPill(r.status)}</td>
        <td class="text-end text-nowrap"><a class="btn btn-sm btn-light" href="/screenings/${esc(r.id)}" title="Open"><i class="bi bi-box-arrow-up-right"></i></a>
          <button class="btn btn-sm btn-light text-danger" data-del="${esc(r.id)}" data-title="${esc(r.job_title)}" title="Delete"><i class="bi bi-trash"></i></button></td></tr>`).join("")}
      </tbody></table>`;
  }

  $("historyTable").addEventListener("click", async (e) => {
    const b = e.target.closest("[data-del]");
    if (!b) return;
    if (!(await confirm({ title: "Delete this screening?", text: `“${b.dataset.title}” and all of its uploaded resumes and results will be permanently deleted. This cannot be undone.`, ok: "Delete" }))) return;
    try { await api(`/api/screenings/${b.dataset.del}`, { method: "DELETE" }); toast("Screening deleted."); load(); }
    catch (err) { toast(err.message, "danger"); }
  });
  $("search").addEventListener("input", App.debounce(render, 120));
  $("statusFilter").addEventListener("change", render);
  load();
})();
