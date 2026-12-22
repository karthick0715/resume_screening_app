/* Shared helpers: API calls, toasts, confirm dialog, formatting. */
"use strict";

const App = (() => {
  // ---------- API ----------
  async function api(path, { method = "GET", json, form, signal } = {}) {
    const headers = { "X-Requested-With": "XMLHttpRequest", Accept: "application/json" };
    let body;
    if (json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
    if (form) body = form;
    let res;
    try {
      res = await fetch(path, { method, headers, body, signal, credentials: "same-origin" });
    } catch (e) {
      if (e.name === "AbortError") throw e;
      throw new Error("Cannot reach the server. Check that the application is still running.");
    }
    if (res.status === 401) { window.location.href = "/login?next=" + encodeURIComponent(location.pathname); throw new Error("Authentication required."); }
    let data = null;
    try { data = await res.json(); } catch (_) { /* non-JSON */ }
    if (!res.ok) {
      const err = new Error((data && data.error) || `Request failed (${res.status}).`);
      err.status = res.status; err.data = data;
      throw err;
    }
    return data;
  }

  /* Upload with progress via XHR (fetch has no upload progress). */
  function upload(path, formData, onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", path);
      xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");
      xhr.responseType = "json";
      xhr.upload.onprogress = (e) => { if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total); };
      xhr.onload = () => {
        const data = xhr.response;
        if (xhr.status >= 200 && xhr.status < 300) resolve(data);
        else reject(new Error((data && data.error) || `Upload failed (${xhr.status}).`));
      };
      xhr.onerror = () => reject(new Error("Network error during upload."));
      xhr.send(formData);
    });
  }

  /* Download a file from the API; shows a toast instead of a JSON page on error. */
  async function download(path) {
    toast("Preparing download…", "info");
    let res;
    try { res = await fetch(path, { credentials: "same-origin" }); }
    catch (_) { toast("Cannot reach the server.", "danger"); return; }
    if (!res.ok) {
      let msg = `Download failed (${res.status}).`;
      try { msg = (await res.json()).error || msg; } catch (_) { /* ignore */ }
      toast(msg, "danger"); return;
    }
    const cd = res.headers.get("Content-Disposition") || "";
    const m = cd.match(/filename="?([^"]+)"?/);
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = m ? m[1] : "download";
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    toast(`Downloaded ${a.download}`);
  }

  // ---------- UI ----------
  function esc(v) {
    return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function toast(message, type = "success") {
    const icons = { success: "check-circle-fill", danger: "x-circle-fill", warning: "exclamation-triangle-fill", info: "info-circle-fill" };
    const colors = { success: "var(--ok)", danger: "var(--bad)", warning: "var(--warn)", info: "var(--info)" };
    const el = document.createElement("div");
    el.className = "toast align-items-center bg-white";
    el.setAttribute("role", type === "danger" ? "alert" : "status");
    el.innerHTML = `<div class="d-flex"><div class="toast-body d-flex gap-2 align-items-start">
        <i class="bi bi-${icons[type] || icons.info}" style="color:${colors[type] || colors.info};font-size:1.1rem"></i>
        <div>${esc(message)}</div></div>
        <button type="button" class="btn-close me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button></div>`;
    document.getElementById("toasts").appendChild(el);
    const t = new bootstrap.Toast(el, { delay: type === "danger" ? 7000 : 4000 });
    el.addEventListener("hidden.bs.toast", () => el.remove());
    t.show();
  }

  function confirm({ title = "Are you sure?", text = "", ok = "Confirm", danger = true } = {}) {
    return new Promise((resolve) => {
      const m = document.getElementById("confirmModal");
      m.querySelector("#confirmTitle").textContent = title;
      m.querySelector("#confirmText").textContent = text;
      const btn = m.querySelector("#confirmOk");
      btn.textContent = ok;
      btn.className = "btn " + (danger ? "btn-danger" : "btn-primary");
      const modal = bootstrap.Modal.getOrCreateInstance(m);
      let result = false;
      const onOk = () => { result = true; modal.hide(); };
      btn.addEventListener("click", onOk, { once: true });
      m.addEventListener("hidden.bs.modal", () => { btn.removeEventListener("click", onOk); resolve(result); }, { once: true });
      modal.show();
    });
  }

  // ---------- formatting ----------
  function fmtDate(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (isNaN(d)) return iso;
    return d.toLocaleString(undefined, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  }
  function fmtBytes(n) {
    if (n == null) return "";
    if (n < 1024) return n + " B";
    if (n < 1048576) return (n / 1024).toFixed(0) + " KB";
    return (n / 1048576).toFixed(1) + " MB";
  }
  function scoreBar(score) {
    if (score == null) return '<span class="muted">—</span>';
    const cls = score >= 70 ? "s-high" : score >= 40 ? "s-mid" : "s-low";
    return `<div class="score" title="Relative Match Score within this screening (not a probability)">
      <div class="bar"><span class="${cls}" style="width:${Math.max(2, score)}%"></span></div>
      <div class="num">${Number(score).toFixed(1)}</div></div>`;
  }
  function statusPill(status) {
    const map = {
      completed: ["st-ok", "Completed"], running: ["st-run", "Running"], queued: ["st-run", "Queued"],
      failed: ["st-bad", "Failed"], draft: ["st-muted", "Draft"],
      shortlisted: ["st-ok", "Shortlisted"], not_shortlisted: ["st-muted", "Not shortlisted"],
      processed: ["st-ok", "Processed"], uploaded: ["st-muted", "Uploaded"],
    };
    const [cls, label] = map[status] || ["st-muted", status];
    return `<span class="status ${cls}">${esc(label)}</span>`;
  }
  function chips(list, cls, max = 6) {
    if (!list || !list.length) return '<span class="small-muted">—</span>';
    const shown = list.slice(0, max).map((s) => `<span class="chip ${cls}">${esc(s)}</span>`).join("");
    const more = list.length > max ? `<span class="chip chip-miss" title="${esc(list.slice(max).join(", "))}">+${list.length - max}</span>` : "";
    return shown + more;
  }
  function rankBadge(rank) {
    if (rank == null) return "—";
    return `<span class="rank-badge ${rank <= 3 ? "rank-" + rank : ""}">${rank}</span>`;
  }
  function fileIcon(ext) {
    const icon = { pdf: "bi-file-earmark-pdf", docx: "bi-file-earmark-word", txt: "bi-file-earmark-text" }[ext] || "bi-file-earmark";
    return `<div class="fi fi-${esc(ext)}"><i class="bi ${icon}"></i></div>`;
  }
  function empty(icon, title, text, actionHtml = "") {
    return `<div class="empty"><div class="ico"><i class="bi bi-${icon}"></i></div><h3>${esc(title)}</h3><p class="mb-3">${esc(text)}</p>${actionHtml}</div>`;
  }
  function debounce(fn, ms = 200) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }

  // ---------- sidebar (mobile) ----------
  document.addEventListener("DOMContentLoaded", () => {
    const sb = document.getElementById("sidebar"), bd = document.getElementById("sidebarBackdrop");
    const toggle = document.getElementById("sidebarToggle");
    if (toggle) toggle.addEventListener("click", () => { sb.classList.add("open"); bd.classList.add("open"); });
    if (bd) bd.addEventListener("click", () => { sb.classList.remove("open"); bd.classList.remove("open"); });
  });

  return { api, upload, download, esc, toast, confirm, fmtDate, fmtBytes, scoreBar, statusPill, chips, rankBadge, fileIcon, empty, debounce };
})();
