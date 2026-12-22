"""Candidate information extraction (Task 9 of the notebook).

Contact details use the notebook's regexes. The name comes from the
notebook's NER model when it is enabled (yashpwr/resume-ner-bert), with the
notebook's header-line fallback. Everything returned here comes from the
resume text; nothing is guessed or filled in.
"""
from __future__ import annotations

import logging
import re
import threading

log = logging.getLogger(__name__)


def header_text(text, n=40):
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    return "\n".join(lines[:n])[:1500]


def extract_contact(text):
    """Regex, not NER. Transformer NER is unreliable on emails and phone
    numbers because the tokeniser shreds them."""

    email = re.findall(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)

    phone = []
    for cand in re.findall(r"(?:\+?\d{1,3}[\s\-]?)?(?:\(?\d{2,5}\)?[\s\-]?)?\d{3,5}[\s\-]?\d{4,6}",
                           text):
        digits = re.sub(r"\D", "", cand)
        if 10 <= len(digits) <= 13:          # filters out years and ID numbers
            phone.append(cand.strip())

    linkedin = re.findall(r"linkedin\.com/in/[A-Za-z0-9\-_%]+", text, flags=re.I)
    github = re.findall(r"github\.com/[A-Za-z0-9\-_]+", text, flags=re.I)

    return {
        "email":    email[0] if email else "",
        "phone":    phone[0] if phone else "",
        "linkedin": linkedin[0] if linkedin else "",
        "github":   github[0] if github else "",
    }


def pick_name(ner_out, fallback_lines):
    """Take the NER name if there is one, else the first plausible header line."""

    for key in ner_out:
        if "NAME" in key.upper() or key.upper() in ("PER", "PERSON"):
            return ner_out[key][0].title()

    for line in fallback_lines.split("\n")[:5]:
        line = line.strip()
        if 1 < len(line.split()) <= 4 and "@" not in line and not re.search(r"\d{4}", line):
            return line.title()

    return ""


class NerExtractor:
    """Lazy wrapper around the notebook's transformers NER pipeline."""

    def __init__(self, model_name, enabled=True, min_score=0.60, device="auto"):
        self.model_name = model_name
        self.enabled = enabled
        self.min_score = min_score
        self.requested_device = device
        self._pipe = None
        self._failed = False
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return self.enabled and not self._failed

    def _load(self):
        with self._lock:
            if self._pipe is not None or self._failed or not self.enabled:
                return self._pipe
            try:
                import torch
                from transformers import pipeline

                if self.requested_device == "auto":
                    dev = 0 if torch.cuda.is_available() else -1
                else:
                    dev = 0 if self.requested_device == "cuda" else -1
                log.info("Loading NER model %s", self.model_name)
                self._pipe = pipeline("ner", model=self.model_name,
                                      aggregation_strategy="simple", device=dev)
            except Exception:  # model download or load failure must not stop screening
                log.exception("NER model failed to load; falling back to header heuristic")
                self._failed = True
            return self._pipe

    def run(self, text):
        """Returns {entity_group: [values]} with duplicates removed."""
        pipe = self._load()
        if pipe is None:
            return {}
        try:
            ents = pipe(text)
        except Exception:
            log.exception("NER failed on one resume")
            return {}

        out = {}
        for e in ents:
            if e["score"] < self.min_score:
                continue
            g = e["entity_group"]
            v = e["word"].replace(" ##", "").strip()
            if len(v) < 2:
                continue
            out.setdefault(g, [])
            if v not in out[g]:
                out[g].append(v)
        return out


def candidate_info(original_text, ner: NerExtractor | None, header_lines=40):
    """Name, contact details and NER entities from the original cased text.

    IMPORTANT (from the notebook): use the original text, not clean_text;
    lowercasing destroys BERT NER on names."""
    head = header_text(original_text, header_lines)
    ents = ner.run(head) if ner is not None and ner.available else {}
    contact = extract_contact(original_text)
    return {
        "name": pick_name(ents, head),
        **contact,
        "ner": ents,
    }
