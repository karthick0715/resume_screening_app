/* Original-resume viewer (PDF/TXT inline, DOCX shows extracted text + download). */
"use strict";
const ResumeViewer = (() => {
  async function open(id, filename, ext) {
    const m = document.getElementById("viewerModal");
    document.getElementById("viewerTitle").textContent = filename;
    const dl = document.getElementById("viewerDownload");
    dl.href = `/api/candidates/${id}/file?download=1`;
    const body = document.getElementById("viewerBody");
    if (ext === "pdf" || ext === "txt") {
      body.innerHTML = `<iframe class="viewer-frame" title="${App.esc(filename)}" src="/api/candidates/${id}/file"></iframe>`;
    } else {
      body.innerHTML = '<div class="text-center p-4"><span class="spinner-border text-primary"></span></div>';
      try {
        const d = await App.api(`/api/candidates/${id}`);
        body.innerHTML = `<div class="callout callout-info mb-3"><i class="bi bi-info-circle"></i><div>Word documents cannot be displayed in the browser. Below is the text extracted from the file; use Download to open the original.</div></div>
          <div class="pre-text" style="max-height:65vh">${App.esc(d.extracted_text || "")}</div>`;
      } catch (e) { body.innerHTML = `<div class="callout callout-bad"><i class="bi bi-x-circle"></i><div>${App.esc(e.message)}</div></div>`; }
    }
    bootstrap.Modal.getOrCreateInstance(m).show();
    m.addEventListener("hidden.bs.modal", () => { body.innerHTML = ""; }, { once: true });
  }
  return { open };
})();
