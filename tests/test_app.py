"""End-to-end API tests covering the 16 required scenarios."""
from __future__ import annotations

import csv
import io
import zipfile

import pytest
from conftest import wait_done
from fixtures import JD_TEXT, make_file

from src.preprocessing import preprocess, split_into_sections, split_jd_into_sections
from src.scoring import normalise, rank


# ---------------------------------------------------------------- helpers
def new_draft(client):
    r = client.post("/api/screenings", json={})
    assert r.status_code == 201
    return r.get_json()["id"]


def upload(client, sid, files):
    data = {"files": [(io.BytesIO(b), name) for name, b in files]}
    r = client.post(f"/api/screenings/{sid}/resumes", data=data, content_type="multipart/form-data")
    return r


def start(client, sid, top_n=5, jd=JD_TEXT, title="Data Analyst"):
    return client.post(f"/api/screenings/{sid}/start",
                       json={"job_title": title, "jd_text": jd, "top_n": top_n})


def run_screening(client, files, top_n=5):
    sid = new_draft(client)
    r = upload(client, sid, files)
    assert r.status_code == 200, r.get_json()
    r = start(client, sid, top_n)
    assert r.status_code == 202, r.get_json()
    p = wait_done(client, sid)
    assert p["status"] == "completed", p
    return sid


def mixed(n, seed=0):
    kinds = ["docx", "pdf", "txt"]
    return [make_file(i, relevance=(i % 10) / 9, kind=kinds[i % 3], seed=seed) for i in range(n)]


# ------------------------------------------------- notebook fidelity -----
def test_preprocess_matches_notebook():
    assert preprocess("Hello • World\thttp://x.com C++ Node.js") == "hello - world c++ node.js"


def test_jd_sections_detected():
    secs, fallback = split_jd_into_sections(preprocess(JD_TEXT))
    assert not fallback
    for k in ("required_skills", "preferred_skills", "responsibilities", "experience"):
        assert k in secs


def test_resume_sections_and_fallback():
    _, text = make_file(1, 1.0, "txt")
    secs, fb = split_into_sections(preprocess(text.decode()))
    assert not fb and {"skills", "experience", "education"} <= set(secs)
    secs, fb = split_into_sections("just one line of text")
    assert fb and "full_text" in secs


def test_normalise_and_rank_like_task8():
    assert normalise([1.0, 1.0]) == [50.0, 50.0]
    ranked = rank([{"id": "a", "raw_score": 2.0}, {"id": "b", "raw_score": 3.0}])
    assert [r["id"] for r in ranked] == ["b", "a"]
    assert ranked[0]["match_score"] == 100.0 and ranked[1]["match_score"] == 0.0


# ------------------------------------------------- required scenarios ----
def test_01_single_resume(client):
    sid = run_screening(client, [make_file(1, 1.0, "docx")], top_n=5)
    res = client.get(f"/api/screenings/{sid}/results").get_json()
    assert res["summary"]["processed"] == 1
    assert len(res["candidates"]) == 1
    assert res["candidates"][0]["match_score"] == 50.0   # single resume -> notebook rule
    assert res["message"]                                   # fewer resumes than Top N


def test_02_multiple_resumes_mixed_formats(client):
    sid = run_screening(client, mixed(9), top_n=5)
    res = client.get(f"/api/screenings/{sid}/results?scope=all").get_json()
    assert res["summary"]["processed"] == 9
    ranks = [c["rank"] for c in res["candidates"]]
    assert ranks == sorted(ranks) == list(range(1, 10))
    scores = [c["raw_score"] for c in res["candidates"]]
    assert scores == sorted(scores, reverse=True)


def test_03_folder_upload_paths_are_flattened_and_lock_files_skipped(client):
    sid = new_draft(client)
    name, data = make_file(1, 1.0, "pdf")
    r = upload(client, sid, [(f"My Resumes/sub/{name}", data), ("My Resumes/~$lock.docx", b"PK\x03\x04x")])
    out = r.get_json()["results"]
    assert out[0]["status"] == "uploaded" and out[0]["filename"] == name
    assert out[1]["status"] == "skipped"


def test_04_invalid_files_rejected(client):
    sid = new_draft(client)
    r = upload(client, sid, [("virus.exe", b"MZ..."), ("fake.pdf", b"not a pdf"),
                             ("empty.txt", b""), ("fake.docx", b"hello")])
    statuses = [x["status"] for x in r.get_json()["results"]]
    assert statuses == ["rejected"] * 4


def test_duplicates_rejected(client):
    sid = new_draft(client)
    f = make_file(1, 1.0, "txt")
    upload(client, sid, [f])
    r = upload(client, sid, [("copy.txt", f[1])])
    assert r.get_json()["results"][0]["status"] == "duplicate"


def test_remove_resume_before_processing(client):
    sid = new_draft(client)
    rid = upload(client, sid, [make_file(1, 1.0, "txt")]).get_json()["results"][0]["id"]
    r = client.delete(f"/api/screenings/{sid}/resumes/{rid}")
    assert r.status_code == 200 and r.get_json()["total_in_screening"] == 0


def test_05_empty_jd_rejected(client):
    assert client.post("/api/jd/validate", json={"jd_text": "   "}).status_code == 422
    sid = new_draft(client)
    upload(client, sid, [make_file(1, 1.0, "txt")])
    r = start(client, sid, jd="")
    assert r.status_code == 422 and "empty" in r.get_json()["error"].lower()


def test_jd_without_scoreable_headings_rejected(client):
    r = client.post("/api/jd/validate", json={"jd_text": "We want a great analyst. " * 20})
    assert r.status_code == 422 and "Required Skills" in r.get_json()["error"]


def test_06_valid_jd(client):
    r = client.post("/api/jd/validate", json={"jd_text": JD_TEXT})
    body = r.get_json()
    assert r.status_code == 200 and body["valid"]
    assert "required_skills" in body["scoreable_sections"]
    assert "SQL" in body["skills"] and "Power BI" in body["skills"]


def test_jd_file_extraction(client):
    from fixtures import make_docx
    r = client.post("/api/jd/extract", data={"file": (io.BytesIO(make_docx(JD_TEXT)), "jd.docx")},
                    content_type="multipart/form-data")
    assert r.status_code == 200 and "Required Skills" in r.get_json()["text"]


def test_07_08_09_hundred_resumes_top5_top10(client):
    sid = run_screening(client, mixed(100, seed=7), top_n=5)
    res = client.get(f"/api/screenings/{sid}/results").get_json()
    assert res["summary"]["processed"] == 100
    assert len(res["candidates"]) == 5                                      # Top 5
    assert [c["rank"] for c in res["candidates"]] == [1, 2, 3, 4, 5]
    assert client.patch(f"/api/screenings/{sid}/top-n", json={"top_n": 10}).status_code == 200
    res = client.get(f"/api/screenings/{sid}/results").get_json()
    assert len(res["candidates"]) == 10                                     # Top 10
    # relevant (analyst) resumes should outrank the unrelated engineering ones
    top = client.get(f"/api/screenings/{sid}/results").get_json()["candidates"]
    assert all("SQL" in c["matched_skills"] for c in top[:5])


def test_10_custom_number(client):
    sid = run_screening(client, mixed(12), top_n=7)
    res = client.get(f"/api/screenings/{sid}/results").get_json()
    assert len(res["candidates"]) == 7 and res["message"] is None


def test_11_fewer_resumes_than_top_n(client):
    sid = run_screening(client, mixed(3), top_n=25)
    res = client.get(f"/api/screenings/{sid}/results").get_json()
    assert len(res["candidates"]) == 3 and "only 3" in res["message"]


def test_12_corrupted_resume_does_not_stop_batch(client):
    bad_pdf = b"%PDF-1.4\n garbage garbage"
    bad_docx = b"PK\x03\x04 broken zip"
    blank_pdf_doc = __import__("pymupdf").open(); blank_pdf_doc.new_page()
    blank_pdf = blank_pdf_doc.tobytes()
    files = mixed(3) + [("broken.pdf", bad_pdf), ("broken.docx", bad_docx), ("scanned.pdf", blank_pdf)]
    sid = run_screening(client, files, top_n=5)
    res = client.get(f"/api/screenings/{sid}/results").get_json()
    assert res["summary"]["processed"] == 3 and res["summary"]["failed"] == 3
    errors = {f["filename"]: f["error"] for f in res["failed"]}
    assert "corrupted" in errors["broken.pdf"].lower()
    assert "corrupted" in errors["broken.docx"].lower()
    assert "no readable text" in errors["scanned.pdf"].lower()


@pytest.fixture()
def finished(client):
    return run_screening(client, mixed(8), top_n=3)


def test_13_export_csv(client, finished):
    r = client.get(f"/api/screenings/{finished}/export/csv")
    assert r.status_code == 200 and "attachment" in r.headers["Content-Disposition"]
    rows = list(csv.DictReader(io.StringIO(r.data.decode("utf-8-sig"))))
    assert len(rows) == 3
    assert {"Job Title", "Screening Date", "Rank", "Match Score (0-100, relative)"} <= set(rows[0])
    assert rows[0]["Job Title"] == "Data Analyst" and rows[0]["Rank"] == "1"


def test_14_export_excel(client, finished):
    import openpyxl
    r = client.get(f"/api/screenings/{finished}/export/xlsx?scope=all")
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    ws = wb["Shortlist"]
    assert "Data Analyst" in ws["A1"].value
    assert ws.max_row == 4 + 8


def test_15_export_pdf(client, finished):
    r = client.get(f"/api/screenings/{finished}/export/pdf")
    assert r.status_code == 200 and r.data.startswith(b"%PDF")
    import pymupdf as fitz
    text = "".join(p.get_text() for p in fitz.open(stream=r.data, filetype="pdf"))
    assert "Data Analyst" in text and "Screening date" in text


def test_16_download_shortlisted_resumes(client, finished):
    r = client.get(f"/api/screenings/{finished}/export/zip")
    z = zipfile.ZipFile(io.BytesIO(r.data))
    names = z.namelist()
    assert len(names) == 3 and names[0].startswith("001_")
    res = client.get(f"/api/screenings/{finished}/results").get_json()
    rid = res["candidates"][0]["id"]
    one = client.get(f"/api/candidates/{rid}/file?download=1")
    assert one.status_code == 200 and "attachment" in one.headers["Content-Disposition"]


def test_candidate_details_only_real_data(client, finished):
    res = client.get(f"/api/screenings/{finished}/results").get_json()
    d = client.get(f"/api/candidates/{res['candidates'][0]['id']}").get_json()
    assert d["row"]["email"].endswith("@example.com")
    assert {"education", "experience", "skills", "projects", "certifications"} <= set(d["profile"])
    assert d["evidence"] and d["extracted_text"]
    assert "stored_name" not in str(d) and "uploads" not in str(d)   # no server paths


# ------------------------------------------------------ security / misc --
def test_csrf_header_required(app):
    c = app.test_client()
    assert c.post("/api/screenings", json={}).status_code == 400


def test_bad_ids_404(client):
    assert client.get("/api/screenings/../../etc/passwd/progress").status_code == 404
    assert client.get("/api/candidates/not-an-id").status_code == 404


def test_cannot_upload_after_start(client, finished):
    r = upload(client, finished, [make_file(99, 1.0, "txt")])
    assert r.status_code == 409


def test_pages_render(client, finished):
    for url in ["/", "/screening/new", "/screenings", f"/screenings/{finished}", "/candidates",
                "/reports", "/settings"]:
        assert client.get(url).status_code == 200, url
    assert client.get("/does-not-exist").status_code == 404


def test_dashboard_stats(client, finished):
    d = client.get("/api/dashboard").get_json()
    assert d["totals"]["uploaded"] == 8 and d["totals"]["shortlisted"] == 3
    assert d["totals"]["not_shortlisted"] == 5
    assert sum(d["score_distribution"]["counts"]) == 8


def test_delete_screening(client, finished):
    assert client.delete(f"/api/screenings/{finished}").status_code == 200
    assert client.get(f"/api/screenings/{finished}").status_code == 404


def test_login_required_when_password_set(app):
    app.config["APP_PASSWORD"] = "s3cret-test"
    c = app.test_client()
    assert c.get("/api/dashboard").status_code == 401
    assert c.get("/").status_code == 302
    assert c.post("/login", data={"username": "admin", "password": "wrong"}).status_code == 401
    assert c.post("/login", data={"username": "admin", "password": "s3cret-test"}).status_code == 302
    assert c.get("/api/dashboard").status_code == 200
