"""Screening engine: the notebook's pipeline, run on one screening's files.

Pipeline per screening (same order as Resume_Scanner.ipynb):
  1. JD: preprocess -> split_jd_into_sections -> embed (query side)
  2. each resume: extract_text -> preprocess -> split_into_sections
                  -> embed_sections (passage side) -> compare_section per
                     SECTION_MAP entry -> raw_score = sum of section scores
  3. rank by raw_score; min-max normalise to the 0-100 Match Score
  4. shortlist = top N
  5. name / contact (regex + optional NER) from the original text

Each resume is processed independently: a corrupted or unreadable file is
marked failed with a reason and the rest of the batch carries on.
"""
from __future__ import annotations

import logging
import time
import traceback

from .database import Database, utcnow
from .embedding import Embedder
from .preprocessing import preprocess, split_display_sections, split_into_sections
from .resume_parser import NerExtractor, candidate_info
from .scoring import rank, raw_score, score_resume
from .skills import compare_skills
from .storage import FileStore
from .text_extraction import ExtractionError, extract_text

log = logging.getLogger(__name__)


class ScreeningEngine:
    def __init__(self, db: Database, store: FileStore, embedder: Embedder,
                 ner: NerExtractor | None, config):
        self.db = db
        self.store = store
        self.embedder = embedder
        self.ner = ner
        self.cfg = config

    # ------------------------------------------------------------------
    def run(self, sid: str) -> None:
        t0 = time.time()
        try:
            self._run(sid)
            log.info("Screening %s completed in %.1fs", sid, time.time() - t0)
        except Exception as exc:
            log.error("Screening %s failed: %s\n%s", sid, exc, traceback.format_exc())
            self.db.update_screening(sid, status="failed", stage="",
                                     error="The screening failed unexpectedly. "
                                           "See the server log for details.",
                                     completed_at=utcnow())

    def _run(self, sid: str) -> None:
        s = self.db.get_screening(sid)
        if s is None:
            return
        items = self.db.list_resume_ids_for_processing(sid)
        self.db.update_screening(sid, status="running", stage="Loading the screening model",
                                 progress_total=len(items), progress_done=0,
                                 started_at=utcnow(), error="",
                                 model_name=self.embedder.model_name)

        self.embedder.load()

        # ---- 1. JD (query side) ----------------------------------------
        self.db.update_screening(sid, stage="Embedding the Job Description")
        jd_sections = s["jd_sections"]
        jd_chunks, jd_vecs = self.embedder.embed_sections(jd_sections, is_query=True)
        jd_skills = s["jd_skills"] or []

        # ---- 2. resumes (passage side) ---------------------------------
        scored = []
        for i, item in enumerate(items, start=1):
            self.db.update_screening(
                sid, stage=f"Analysing resume {i} of {len(items)}", progress_done=i - 1)
            result = self._process_resume(sid, item, jd_vecs, jd_chunks, jd_skills)
            if result is not None:
                scored.append(result)
        self.db.update_screening(sid, progress_done=len(items), stage="Ranking candidates")

        # ---- 3/4. rank + shortlist -------------------------------------
        self.apply_ranking(sid, scored, s["top_n"])

        self.db.update_screening(sid, status="completed", stage="", completed_at=utcnow())

    def _process_resume(self, sid, item, jd_vecs, jd_chunks, jd_skills):
        rid = item["id"]
        try:
            path = self.store.path(sid, item["stored_name"])
            text = extract_text(path, max_pages=self.cfg.MAX_PDF_PAGES,
                                max_chars=self.cfg.MAX_TEXT_CHARS)
        except ExtractionError as exc:
            self.db.update_resume(rid, status="failed", error=str(exc))
            return None
        except Exception:
            log.exception("Extraction crashed for resume %s", rid)
            self.db.update_resume(rid, status="failed",
                                  error="The file could not be read.")
            return None

        if len(text.split()) < 5:
            self.db.update_resume(
                rid, status="failed", text=text,
                error="No readable text was found. The file may be a scanned image "
                      "(OCR is not supported) or empty.")
            return None

        try:
            clean = preprocess(text)
            sections, fallback = split_into_sections(clean)
            res_chunks, res_vecs = self.embedder.embed_sections(sections, is_query=False)
            sec_scores, evidence = score_resume(jd_vecs, jd_chunks, res_vecs, res_chunks,
                                                self.cfg.TOP_EVIDENCE)
            rs = raw_score(sec_scores)
            info = candidate_info(text, self.ner, self.cfg.HEADER_LINES)
            matched, missing = compare_skills(jd_skills, clean)
        except Exception:
            log.exception("Scoring failed for resume %s", rid)
            self.db.update_resume(rid, status="failed",
                                  error="The resume could not be analysed.")
            return None

        self.db.update_resume(
            rid, status="processed", error="", text=text, clean_text=clean,
            display_sections=split_display_sections(text), used_fallback=int(fallback),
            name=info["name"], email=info["email"], phone=info["phone"],
            linkedin=info["linkedin"], github=info["github"], ner=info["ner"],
            section_scores=sec_scores, evidence=evidence,
            matched_skills=matched, missing_skills=missing, raw_score=rs)
        return {"id": rid, "raw_score": rs}

    # ------------------------------------------------------------------
    def apply_ranking(self, sid, scored, top_n):
        ordered = rank(scored)
        for it in ordered:
            self.db.update_resume(it["id"], rank=it["rank"], match_score=it["match_score"],
                                  shortlisted=int(it["rank"] <= top_n))

    def reapply_top_n(self, sid, top_n):
        """Change the shortlist size of a finished screening without re-scoring."""
        with self.db.connect() as c:
            c.execute("UPDATE resumes SET shortlisted = CASE WHEN rank IS NOT NULL AND rank <= ? "
                      "THEN 1 ELSE 0 END WHERE screening_id=?", (top_n, sid))
        self.db.update_screening(sid, top_n=top_n)
