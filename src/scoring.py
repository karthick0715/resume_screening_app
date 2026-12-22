"""Section comparison, scoring and ranking (Tasks 7a and 8 of the notebook).

``compare_section`` and ``SECTION_MAP`` are unchanged. ``rank`` reproduces
Task 8: raw_score is the sum of the section scores, candidates are ranked by
raw_score, and the displayed score is a min-max normalisation of raw_score
across the resumes in this screening (all equal -> 50).

Two robustness changes, both documented in the README:
  * a section score of None (the resume had none of the target sections)
    counts as 0 in the sum; the notebook would have raised a TypeError.
  * the notebook's ``years`` column counted lines in the experience section
    and raised KeyError when the section was missing; it is not reproduced,
    because it was not a number of years.
"""
from __future__ import annotations

import numpy as np

# which resume sections each JD section is allowed to match against,
# in priority order
SECTION_MAP = {
    "required_skills":  ["skills", "experience", "projects"],
    "experience":       ["experience", "summary"],
    "responsibilities": ["experience", "projects"],
    "preferred_skills": ["skills", "projects", "experience"],
}


def compare_section(jd_vecs_sec, jd_chunks_sec, res_vecs, res_chunks, targets, top_evidence=3):
    """Max-pool each JD chunk against the resume, then average.

    Mean-of-max answers 'is every JD requirement covered somewhere?'
    Plain mean would punish a resume for containing anything off-topic."""

    # resume used the fallback -> only one block exists
    if "full_text" in res_vecs:
        targets = ["full_text"]

    mats, texts, srcs = [], [], []

    for t in targets:
        if t in res_vecs and len(res_vecs[t]) > 0:
            mats.append(res_vecs[t])
            texts.extend(res_chunks[t])
            srcs.extend([t] * len(res_chunks[t]))

    if not mats or len(jd_vecs_sec) == 0:
        return None, []

    R = np.vstack(mats)

    sim = jd_vecs_sec @ R.T            # (n_jd_chunks, n_resume_chunks)

    best_idx = sim.argmax(axis=1)
    best_val = sim.max(axis=1)

    score = float(best_val.mean())

    evidence = []
    for i in range(len(best_val)):
        j = int(best_idx[i])
        evidence.append({
            "jd_chunk":       jd_chunks_sec[i],
            "resume_chunk":   texts[j],
            "resume_section": srcs[j],
            "sim":            round(float(best_val[i]), 4),
        })

    evidence.sort(key=lambda e: e["sim"], reverse=True)

    return score, evidence[:top_evidence]


def score_resume(jd_vecs, jd_chunks, res_vecs, res_chunks, top_evidence=3):
    """Per-resume loop body of Task 7a."""
    scores, evid = {}, {}
    for jd_sec, targets in SECTION_MAP.items():
        if jd_sec not in jd_vecs:
            continue
        s, e = compare_section(jd_vecs[jd_sec], jd_chunks[jd_sec],
                               res_vecs, res_chunks, targets, top_evidence)
        scores[jd_sec] = s
        evid[jd_sec] = e
    return scores, evid


def raw_score(section_scores):
    """Task 8: sum of the section scores (None counted as 0)."""
    return float(sum(v for v in section_scores.values() if v is not None))


def normalise(raw_scores):
    """Task 8 min-max normalisation to 0-100 across this screening's pool."""
    if not raw_scores:
        return []
    lo, hi = min(raw_scores), max(raw_scores)
    if hi - lo < 1e-6:
        return [50.0 for _ in raw_scores]
    return [round((r - lo) / (hi - lo) * 100, 1) for r in raw_scores]


def rank(items, key="raw_score"):
    """Sort by raw score, highest first, and attach 1-based ranks plus the
    normalised match score. ``items`` is a list of dicts with ``raw_score``."""
    fits = normalise([it[key] for it in items])
    for it, f in zip(items, fits):
        it["match_score"] = f
    ordered = sorted(items, key=lambda it: it[key], reverse=True)
    for i, it in enumerate(ordered, start=1):
        it["rank"] = i
    return ordered
