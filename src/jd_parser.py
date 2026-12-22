"""Job Description analysis and validation.

Runs the notebook's ``preprocess`` and ``split_jd_into_sections`` and checks
that the JD can actually be scored. The notebook scores only the JD sections
listed in ``SECTION_MAP`` (required_skills, experience, responsibilities,
preferred_skills). A JD where none of those headings are found would give
every resume a score of 0, so it is rejected with an explanation instead of
producing a meaningless ranking.
"""
from __future__ import annotations

from .preprocessing import preprocess, split_jd_into_sections
from .scoring import SECTION_MAP
from .skills import find_skills, jd_skill_source

SECTION_LABELS = {
    "role": "Role / Overview",
    "required_skills": "Required Skills",
    "preferred_skills": "Preferred Skills",
    "responsibilities": "Responsibilities",
    "experience": "Experience",
    "education": "Education",
    "full_text": "Full Text (no headings found)",
}


class JDValidationError(ValueError):
    pass


def analyse_jd(jd_text: str, min_words: int = 30) -> dict:
    """Return the JD's cleaned text, sections and skills, or raise
    JDValidationError with a recruiter-friendly message."""
    text = (jd_text or "").strip()
    if not text:
        raise JDValidationError("The Job Description is empty.")

    jd_clean = preprocess(text)
    n_words = len(jd_clean.split())
    if n_words < min_words:
        raise JDValidationError(
            f"The Job Description is too short ({n_words} words). "
            f"Please provide at least {min_words} words.")

    sections, fallback = split_jd_into_sections(jd_clean)
    scoreable = [s for s in SECTION_MAP if s in sections]
    if not scoreable:
        raise JDValidationError(
            "No scoreable sections were found in the Job Description. The screening "
            "model compares resumes against these JD sections: Required Skills, "
            "Responsibilities, Experience and Preferred Skills. Add at least one of "
            "these as a heading on its own line (for example 'Required Skills:' or "
            "'Key Responsibilities') and try again.")

    skills = find_skills(jd_skill_source(sections, jd_clean))

    return {
        "clean_text": jd_clean,
        "word_count": n_words,
        "sections": sections,
        "used_fallback": fallback,
        "scoreable_sections": scoreable,
        "skills": skills,
    }


def describe_sections(sections: dict) -> list[dict]:
    return [
        {"key": k, "label": SECTION_LABELS.get(k, k.replace("_", " ").title()),
         "scored": k in SECTION_MAP, "words": len(v.split()), "preview": v[:400]}
        for k, v in sections.items()
    ]
