"""Test setup.

By default the tests use a small deterministic stand-in encoder so they run
in seconds without downloading 1.3 GB of model weights. The stand-in only
replaces ``SentenceTransformer.encode``; every other step (extraction,
preprocessing, sectioning, chunking, mean-of-max scoring, ranking, exports)
is the real code. Set RUN_REAL_MODEL=1 to run the same tests against the real
BAAI/bge-large-en-v1.5 model.
"""
from __future__ import annotations

import hashlib
import os
import re
import sys
import time
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

USE_REAL = os.environ.get("RUN_REAL_MODEL") == "1"
_REAL = None


class HashingEncoder:
    """Bag-of-words hashed into 512 dims, L2-normalised."""
    DIM = 512

    def encode(self, texts, batch_size=16, normalize_embeddings=True, convert_to_numpy=True,
               show_progress_bar=False):
        out = np.zeros((len(texts), self.DIM), dtype="float32")
        for i, t in enumerate(texts):
            for tok in re.findall(r"[a-z0-9+#]+", t.lower()):
                h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
                out[i, h % self.DIM] += 1.0
            n = np.linalg.norm(out[i])
            if n:
                out[i] /= n
        return out


@pytest.fixture()
def app(tmp_path, monkeypatch):
    import config as cfgmod

    class Cfg(cfgmod.TestConfig):
        DATA_DIR = tmp_path
        INSTANCE_DIR = tmp_path / "instance"
        UPLOAD_DIR = tmp_path / "uploads"
        RESUME_UPLOAD_DIR = tmp_path / "uploads" / "resumes"
        JD_UPLOAD_DIR = tmp_path / "uploads" / "job_descriptions"
        OUTPUT_DIR = tmp_path / "outputs"
        LOG_DIR = tmp_path / "logs"
        DATABASE_PATH = tmp_path / "test.db"
        APP_PASSWORD = ""

    from app import Services, create_app

    Cfg.ensure_dirs()
    svc = Services(Cfg)
    if USE_REAL:
        # load the real models once and share them across tests
        global _REAL
        if _REAL is None:
            from src.resume_parser import NerExtractor
            ner = NerExtractor(Cfg.NER_MODEL, True, Cfg.NER_MIN_SCORE, Cfg.DEVICE)
            _REAL = (svc.embedder, ner)
        svc.embedder, svc.ner = _REAL
        svc.engine.embedder, svc.engine.ner = _REAL
    else:
        svc.embedder._model = HashingEncoder()
        svc.embedder.dim = HashingEncoder.DIM
        svc.embedder.device = "cpu"
    application = create_app(Cfg, services=svc)
    yield application


@pytest.fixture()
def client(app):
    c = app.test_client()
    c.environ_base["HTTP_X_REQUESTED_WITH"] = "XMLHttpRequest"
    return c


def wait_done(client, sid, timeout=600):
    t0 = time.time()
    while time.time() - t0 < timeout:
        p = client.get(f"/api/screenings/{sid}/progress").get_json()
        if p["status"] in ("completed", "failed"):
            return p
        time.sleep(0.2)
    raise TimeoutError("screening did not finish")
