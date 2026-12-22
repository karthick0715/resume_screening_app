/* Candidate profile page. */
"use strict";
(async () => {
  const { api, esc, toast, scoreBar, chips, rankBadge, statusPill, fmtDate } = App;
  const $ = (id) => document.getElementById(id);
  const rid = $("cdRoot").dataset.resumeId;

  let d;
  try { d = await api(`/api/candidates/${rid}`); }
  catch (e) { toast(e.message, "danger"); $("cdProfile").innerHTML = `<div class="callout callout-bad"><i class="bi bi-x-circle"></i><div>${esc(e.message)}</div></div>`; return; }

  const r = d.row;
  const name = r.name || "Name not found in resume";
  document.title = `${name} · Candidate`;
  $("cdSub").textContent = `${d.screening.job_title} · ${r.filename}`;
  $("backLink").href = `/screenings/${d.screening.id}`;
  $("downloadBtn").href = `/api/candidates/${rid}/file?download=1`;
  $("viewBtn").addEventListener("click", () => ResumeViewer.open(rid, r.filename, r.ext));

  $("cdName").textContent = name;
  $("cdAvatar").textContent = r.name ? r.name.split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase() : "?";
  $("cdDesignation").textContent = d.designation ? `${d.designation} (detected by NER)` : "";

  if (r.status === "failed") {
    $("cdRankRow").innerHTML = `${statusPill("failed")}`;
    $("cdScore").innerHTML = `<div class="callout callout-bad"><i class="bi bi-x-circle"></i><div>${esc(r.error)}</div></div>`;
  } else {
    $("cdRankRow").innerHTML = `${rankBadge(r.rank)} <span class="small-muted">Rank in this screening</span> <span class="ms-auto">${statusPill(r.shortlisted ? "shortlisted" : "not_shortlisted")}</span>`;
    $("cdScore").innerHTML = scoreBar(r.match_score);
    $("cdRaw").textContent = r.raw_score != null ? `Raw similarity (sum of section scores): ${r.raw_score}` : "";
  }

  const c = d.contact;
  const kv = (icon, val, href) => val ? `<div class="kv"><i class="bi bi-${icon}"></i>${href ? `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(val)}</a>` : esc(val)}</div>` : "";
  const contactHtml = kv("envelope", c.email, c.email && "mailto:" + c.email) + kv("telephone", c.phone) +
    kv("linkedin", c.linkedin, c.linkedin && "https://" + c.linkedin) + kv("github", c.github, c.github && "https://" + c.github);
  $("cdContact").innerHTML = contactHtml || '<span class="small-muted">No contact details found in the resume.</span>';

  $("cdMatched").innerHTML = chips(r.matched_skills, "chip-ok", 100);
  $("cdMissing").innerHTML = chips(r.missing_skills, "chip-miss", 100);

  const secs = Object.entries(d.section_scores);
  $("cdSections").innerHTML = secs.length ? secs.map(([k, v]) => `
    <div class="mb-3"><div class="d-flex justify-content-between small mb-1"><span class="fw-semibold">${esc(k)}</span><span class="text-secondary">${v == null ? "no matching section" : v.toFixed(4)}</span></div>
    <div class="progress" style="height:6px"><div class="progress-bar" style="width:${v == null ? 0 : Math.max(0, v) * 100}%"></div></div></div>`).join("") +
    '<p class="small-muted mb-0">Cosine similarity (mean of best matches) between each JD section and the relevant resume sections. The raw score is their sum.</p>'
    : '<span class="small-muted">No section scores.</span>';

  const LABELS = { summary: "Summary", education: "Education", experience: "Work experience", skills: "Technical skills", projects: "Projects", certifications: "Certifications", achievements: "Achievements" };
  const profile = Object.entries(d.profile);
  const missingSecs = ["education", "experience", "skills", "projects", "certifications"].filter((k) => !d.profile[k]).map((k) => LABELS[k]);
  $("cdProfile").innerHTML = (profile.length ? profile.map(([k, v]) => `<div class="section-block"><h3>${esc(LABELS[k] || k)}</h3><div style="white-space:pre-wrap;font-size:.88rem">${esc(v)}</div></div>`).join("")
      : '<div class="callout callout-warn"><i class="bi bi-exclamation-triangle"></i><div>No standard section headings were found in this resume, so it was scored as one block. See the extracted content below.</div></div>') +
    (missingSecs.length && profile.length ? `<p class="small-muted mt-3 mb-0">Not found in this resume: ${esc(missingSecs.join(", "))}.</p>` : "");

  $("cdEvidence").innerHTML = d.evidence.length ? d.evidence.map((sec) => `
    <div class="section-block"><h3>${esc(sec.jd_section)}</h3>
    ${sec.items.map((e) => `<div class="evidence"><div><span class="sim">${e.sim.toFixed(3)}</span> <span class="small-muted">from resume section “${esc(e.resume_section)}”</span></div>
      <div class="mt-1"><span class="small-muted">JD:</span> ${esc(e.jd_chunk)}</div>
      <div class="mt-1"><span class="small-muted">Resume:</span> ${esc(e.resume_chunk)}</div></div>`).join("") || '<span class="small-muted">No matching resume sections.</span>'}
    </div>`).join("") : '<span class="small-muted">No evidence available.</span>';

  $("cdText").textContent = d.extracted_text || "No text extracted.";
})();
