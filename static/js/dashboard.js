"use strict";
(async () => {
  const { api, esc, fmtDate, statusPill, toast, empty } = App;
  let d;
  try { d = await api("/api/dashboard"); }
  catch (e) { toast(e.message, "danger"); return; }

  const t = d.totals;
  const set = (k, v, hint) => {
    document.querySelector(`[data-stat="${k}"]`).textContent = v;
    if (hint) document.querySelector(`[data-hint="${k}"]`).textContent = hint;
  };
  set("uploaded", t.uploaded.toLocaleString(), `${t.completed_screenings} completed screening${t.completed_screenings === 1 ? "" : "s"}`);
  set("processed", t.processed.toLocaleString(), t.failed ? `${t.failed} could not be read` : "All readable");
  set("shortlisted", t.shortlisted.toLocaleString(), "Within the requested Top N");
  set("not_shortlisted", t.not_shortlisted.toLocaleString(), "Ranked below Top N");
  set("avg_match_score", t.avg_match_score == null ? "—" : t.avg_match_score.toFixed(1),
      t.avg_raw_score == null ? "Relative score, 0–100" : `Avg raw similarity ${t.avg_raw_score}`);

  // recent activity
  const rt = document.getElementById("recentTable");
  if (!d.recent.length) {
    rt.innerHTML = empty("inbox", "No screenings yet", "Start your first screening to see activity here.",
      '<a href="/screening/new" class="btn btn-primary btn-sm">New Screening</a>');
  } else {
    rt.innerHTML = `<table class="table table-x"><thead><tr><th>Job title</th><th>Resumes</th><th>Shortlisted</th><th>Status</th><th>Date</th></tr></thead><tbody>
      ${d.recent.map((r) => `<tr>
        <td><a class="cand-name" href="/screenings/${esc(r.id)}">${esc(r.job_title || "Untitled")}</a></td>
        <td>${r.total_resumes}</td><td>${r.shortlisted ?? 0}</td>
        <td>${statusPill(r.status)}</td><td class="small-muted">${fmtDate(r.completed_at || r.created_at)}</td></tr>`).join("")}
      </tbody></table>`;
  }

  if (typeof Chart === "undefined") return;
  Chart.defaults.font.family = "Inter, system-ui, sans-serif";
  Chart.defaults.color = "#64748b";
  const grid = { color: "#eef2f7" };

  new Chart(document.getElementById("scoreChart"), {
    type: "bar",
    data: { labels: d.score_distribution.labels, datasets: [{ label: "Resumes", data: d.score_distribution.counts, backgroundColor: "#6366f1", borderRadius: 6, maxBarThickness: 36 }] },
    options: { maintainAspectRatio: false, plugins: { legend: { display: false } },
      scales: { x: { grid: { display: false }, title: { display: true, text: "Relative match score" } }, y: { beginAtZero: true, ticks: { precision: 0 }, grid } } },
  });

  const hasOutcome = t.shortlisted + t.not_shortlisted + t.failed > 0;
  new Chart(document.getElementById("outcomeChart"), {
    type: "doughnut",
    data: { labels: ["Shortlisted", "Not shortlisted", "Unreadable"],
      datasets: [{ data: hasOutcome ? [t.shortlisted, t.not_shortlisted, t.failed] : [0, 0, 0], backgroundColor: ["#059669", "#cbd5e1", "#f87171"], borderWidth: 0 }] },
    options: { maintainAspectRatio: false, cutout: "68%", plugins: { legend: { position: "bottom" } } },
  });

  new Chart(document.getElementById("activityChart"), {
    type: "line",
    data: { labels: d.activity.map((a) => a.day), datasets: [{ label: "Resumes", data: d.activity.map((a) => a.n), borderColor: "#4f46e5", backgroundColor: "rgba(79,70,229,.12)", fill: true, tension: .35, pointRadius: 3 }] },
    options: { maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: { grid: { display: false } }, y: { beginAtZero: true, ticks: { precision: 0 }, grid } } },
  });
})();
