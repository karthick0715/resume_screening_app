"""Preprocessing and section splitting.

These functions are copied from Resume_Scanner.ipynb without changing their
behaviour:
  * Task 3  -> preprocess
  * Task 4  -> SECTION_HEADINGS, match_heading, split_into_sections
  * Task 5  -> JD_HEADING_MAP, DROP_SECTIONS, clean_heading_candidate,
               lookup_section, match_jd_heading, split_jd_into_sections

``split_display_sections`` is new. It reuses the same heading matcher on the
original (cased) text so the candidate profile page can show "Education",
"Projects" etc. in readable form. It is used for display only and never for
scoring.
"""
from __future__ import annotations

import re

# --------------------------------------------------------------------------
# Task 3: preprocessing (JD + resumes)
# --------------------------------------------------------------------------


def preprocess(text):
    if not isinstance(text, str):
        return ""

    # lowercase
    text = text.lower()
    # normalise bullets and tabs
    text = text.replace("\t", " ")
    text = re.sub(r"[•‣▪◦●·∙]", "-", text)

    # drop urls
    text = re.sub(r"http\S+|www\.\S+", " ", text)

    # keep letters, digits and the symbols that matter in tech terms
    # (c++, node.js, ci/cd, 3.5, r&d)
    text = re.sub(r"[^a-z0-9+#./\-,()&@:\n ]", " ", text)

    # tidy whitespace, but keep line breaks
    text = re.sub(r"[ ]{2,}", " ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# --------------------------------------------------------------------------
# Task 4: split resume into sections
# --------------------------------------------------------------------------

# canonical section -> variants seen in real resumes
SECTION_HEADINGS = {
    "summary":        ["summary", "professional summary", "career summary", "profile",
                       "about me", "objective", "career objective"],
    "skills":         ["skills", "technical skills", "key skills", "core competencies",
                       "technical expertise", "technologies", "tech stack", "skill set"],
    "experience":     ["experience", "work experience", "professional experience",
                       "employment history", "work history", "career history", "employment"],
    "projects":       ["projects", "academic projects", "personal projects",
                       "key projects", "project experience"],
    "education":      ["education", "academic background", "academic qualifications",
                       "educational qualification", "qualifications"],
    "certifications": ["certifications", "certification", "courses", "training",
                       "licenses and certifications"],
    "achievements":   ["achievements", "awards", "accomplishments", "honors",
                       "publications", "extracurricular"],
}


def match_heading(line):

    line = line.strip().strip(":").strip("-").strip()

    # headings are short; a long line is body text
    if len(line.split()) > 5 or len(line) < 3:
        return None

    for section, variants in SECTION_HEADINGS.items():
        for v in variants:
            if line == v or line.startswith(v):
                return section

    return None


def split_into_sections(text):

    sections = {}
    current = "header"          # name / contact sits above the first heading
    buffer = []

    for line in text.split("\n"):

        heading = match_heading(line)

        if heading:
            if buffer:
                sections[current] = sections.get(current, "") + "\n" + "\n".join(buffer)
            current = heading
            buffer = []
        else:
            if line.strip():
                buffer.append(line.strip())

    if buffer:
        sections[current] = sections.get(current, "") + "\n" + "\n".join(buffer)

    sections = {k: v.strip() for k, v in sections.items() if v.strip()}

    # FALLBACK: no real headings found -> treat the whole resume as one block
    real = [k for k in sections if k != "header"]

    if len(real) < 2:
        return {"full_text": text.strip()}, True

    return sections, False


def split_display_sections(original_text):
    """Same heading rules as ``split_into_sections``, applied to the original
    cased text (heading detection runs on the lowercased line). Separator
    lines such as ----- are dropped. Display only; not used for scoring."""

    sections = {}
    current = "header"
    buffer = []

    def flush():
        if buffer:
            sections[current] = (sections.get(current, "") + "\n" + "\n".join(buffer)).strip()

    for raw in (original_text or "").split("\n"):
        line = raw.strip()
        heading = match_heading(line.lower())
        if heading:
            flush()
            current = heading
            buffer = []
        elif line and not set(line) <= set("-=_*#~ "):
            buffer.append(line)
    flush()
    return {k: v for k, v in sections.items() if v.strip()}


# --------------------------------------------------------------------------
# Task 5: split the JD into sections
# --------------------------------------------------------------------------

JD_HEADING_MAP = {
    "role":             ["job title", "title", "role", "position", "designation",
                         "about the role", "role overview", "job summary",
                         "about the job", "overview"],
    "required_skills":  ["required skills", "requirements", "must have", "must haves",
                         "required qualifications", "skills required", "key skills",
                         "technical skills", "what we are looking for", "who you are",
                         "essential skills", "mandatory skills", "technical requirements"],
    "preferred_skills": ["preferred skills", "nice to have", "good to have", "bonus",
                         "preferred qualifications", "desirable", "plus points",
                         "added advantage"],
    "responsibilities": ["responsibilities", "key responsibilities", "what you will do",
                         "what you'll do", "duties", "job description", "your role",
                         "day to day"],
    "experience":       ["experience", "experience required", "work experience",
                         "years of experience", "eligibility"],
    "education":        ["education", "qualification", "qualifications",
                         "educational qualification", "academic requirements"],
    "company":          ["about us", "about the company", "who we are", "company overview"],
    "benefits":         ["benefits", "what we offer", "perks", "compensation", "salary"],
}

DROP_SECTIONS = ["company", "benefits"]


def clean_heading_candidate(line):
    """Strip markdown decoration: ## heading ##, **bold**, trailing colon."""
    s = line.strip()
    s = s.strip("#").strip()
    s = s.replace("*", "").replace("_", "")
    s = s.strip("-").strip("=").strip()
    s = s.strip(":").strip()
    return s.lower().strip()


def lookup_section(candidate):

    if len(candidate) < 3 or len(candidate.split()) > 6:
        return None

    for section, variants in JD_HEADING_MAP.items():
        for v in variants:
            if candidate == v or candidate.startswith(v):
                return section

    return None


def match_jd_heading(line):
    """Returns (section, inline_content).

    Handles 'experience: 2+ years' by returning ('experience', '2+ years')
    so the value survives instead of being eaten as a heading."""

    raw = line.strip()

    # separator lines like ---, ===, ***
    if not raw or set(raw) <= set("-=_#* "):
        return None, ""

    head, sep, rest = raw.partition(":")

    if sep:
        section = lookup_section(clean_heading_candidate(head))
        if section:
            return section, rest.strip()

    section = lookup_section(clean_heading_candidate(raw))
    if section:
        return section, ""

    return None, ""


def split_jd_into_sections(text):

    sections = {}
    current = "role"
    buffer = []

    def flush():
        if buffer:
            sections[current] = (sections.get(current, "") + "\n" + "\n".join(buffer)).strip()

    for line in text.split("\n"):

        section, inline = match_jd_heading(line)

        if section:
            flush()
            current = section
            buffer = [inline] if inline else []
        else:
            if line.strip() and not set(line.strip()) <= set("-=_#* "):
                buffer.append(line.strip())

    flush()

    sections = {k: v.strip() for k, v in sections.items() if v.strip()}

    for noise in DROP_SECTIONS:
        sections.pop(noise, None)

    if len([k for k in sections if k != "role"]) < 1:
        return {"full_text": text.strip()}, True

    return sections, False
