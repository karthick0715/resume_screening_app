# AI-Powered Resume Screening System

A Flask web app for HR teams and recruiters. You add a Job Description (JD) and upload many resumes (or a whole folder). The app ranks every resume against the JD and shortlists the **Top N** candidates you ask for. The ranking uses the pipeline from `Resume_Scanner.ipynb` unchanged.

> **Decision support only.** The Match Score shows how closely a resume's text matches the JD. It is not a hiring probability and not a hiring recommendation. The app does not infer protected or sensitive personal characteristics.

---

## 1. How the existing ML pipeline is reused

`Resume_Scanner.ipynb` contains no trained classifier and no `.pkl` files. It does **semantic retrieval** with a pretrained embedding model. The app uses each step exactly as the notebook does:

| Notebook task | What it does | Where it lives in the app |
|---|---|---|
| Task 1: Reading files | PyMuPDF for PDF; python-docx for paragraphs and table cells; UTF-8 for TXT | `src/text_extraction.py` |
| Task 3: Preprocessing | lowercase, normalise bullets, drop URLs, keep tech symbols (`c++`, `node.js`, `ci/cd`) | `src/preprocessing.py::preprocess` |
| Task 4: Resume sections | heading dictionary → summary / skills / experience / projects / education / certifications / achievements, with a fallback to the full text | `split_into_sections` |
| Task 5: JD sections | role / required_skills / preferred_skills / responsibilities / experience / education; drops company and benefits | `split_jd_into_sections` |
| Task 6: Chunk + embed | `BAAI/bge-large-en-v1.5`, query prefix on the JD side, 60-word line-preserving chunks, normalised embeddings | `src/embedding.py` |
| Task 7a: Compare | `SECTION_MAP`; for each JD chunk, the best-matching chunk in the mapped resume sections; the section score is the mean of those best matches, kept with the top-3 evidence pairs | `src/scoring.py::compare_section` |
| Task 8: Rank | `raw_score` = sum of section scores; rank by `raw_score`; min-max to 0–100 (all scores equal → 50) | `src/scoring.py::rank` |
| Task 9: Contact + NER | regexes for email, phone, LinkedIn and GitHub; `yashpwr/resume-ner-bert` on the header lines, with the notebook's fallback name heuristic | `src/resume_parser.py` |

**What the score means.** The **Match Score (0–100)** is the notebook's min-max normalised `fit_score`. It is *relative to the resumes in the same screening*: 100 is the closest resume in that batch and 0 the furthest. Scores from different screenings cannot be compared. The underlying **raw similarity** (the sum of the cosine section scores) appears next to it, in the candidate profile and in the exports.

### Small, documented differences from the notebook
1. **A section score of `None` counts as 0.** `compare_section` returns `None` when a resume has none of the target sections. In the notebook, `sum()` would then raise a `TypeError`.
2. **The notebook's `years` column is not reproduced.** It counted *lines* in the experience section, not years, and raised a `KeyError` when that section was missing.
3. **NER runs on every resume, not only the shortlist.** The shortlist size can be changed after screening, so every candidate needs a name.
4. **JD validation.** The notebook scores only the JD sections in `SECTION_MAP`. A JD with none of those headings would give every resume a score of 0, so the app rejects it and explains which headings to add.
5. **Skills columns (new).** "Matching" and "Missing" skills come from a transparent keyword check against a skills vocabulary (`src/skills.py`). They are shown for convenience and **do not affect the ranking**. "Missing" means the word was not found in the resume text.

---

## 2. Features

* **Dashboard**: resumes uploaded, processed, shortlisted and not shortlisted; average match score; charts; recent activity.
* **JD management**: job title, a text editor for the JD, upload of TXT/PDF/DOCX (text is extracted automatically), editing before screening, and a validation preview that shows the detected sections and skills.
* **Resume upload**: multiple files, a whole folder (folder picker, or drag and drop a folder), drag and drop, extension, signature and size checks, duplicate detection (SHA-256), per-file upload progress, a list of successful and failed uploads, and removing files before screening.
* **Top N**: Top 5 / 10 / 15 / 20 / 25 / Custom. If you ask for more than are available, all candidates are shown with a message. The shortlist size can be changed after screening without re-scoring.
* **Background screening**: the request returns at once and a worker thread processes the resumes while the page polls for progress. A corrupted or scanned (image-only) file is marked failed with a reason, and the rest of the batch continues.
* **Results table**: rank, name, file, email, phone, match score, matching skills, missing skills, status and a resume viewer. You can sort, search by name and filter by score.
* **Candidate profile**: contact details, plus education, experience, skills, projects and certifications *only as found in the resume*. Also shows the score for each JD section, "why this score" evidence (the closest JD↔resume passages), the full extracted text, and the original file.
* **Exports**: CSV, Excel, PDF report, individual resumes, and all shortlisted resumes as a ZIP. Each export includes the job title, screening date, rank and score.
* **History, Candidates, Reports and Settings pages.**

---

## 3. Project structure

```
resume_screening_app/
├── app.py                  # Flask app factory, security, error handling, server entry point
├── config.py               # all settings (environment variables)
├── colab_launcher.py       # start/stop app + Cloudflare quick tunnel in Colab
├── Run_in_Colab.ipynb      # step-by-step Colab notebook
├── run_windows.ps1         # one-command start on Windows 11
├── package_zip.py          # build a clean ZIP of the project
├── requirements.txt / requirements-dev.txt
├── src/
│   ├── text_extraction.py  # notebook Task 1 (+ safety limits)
│   ├── preprocessing.py    # notebook Tasks 3–5 (verbatim)
│   ├── embedding.py        # notebook Task 6
│   ├── scoring.py          # notebook Tasks 7a & 8
│   ├── resume_parser.py    # notebook Task 9
│   ├── jd_parser.py        # JD analysis & validation
│   ├── skills.py           # keyword skill check (display only)
│   ├── resume_screening.py # orchestration of the pipeline per screening
│   ├── jobs.py             # background worker
│   ├── database.py         # SQLite persistence
│   ├── storage.py          # safe upload storage
│   └── report_generator.py # CSV / Excel / PDF / ZIP
├── routes/                 # pages + REST API blueprints
├── templates/              # Jinja pages (Bootstrap 5)
├── static/                 # css, js, images
├── tests/                  # pytest suite (the 16 required scenarios + security)
└── data/                   # created at runtime: database, uploads, logs (git-ignored)
```

### REST API

| Method & path | Purpose |
|---|---|
| `GET /api/dashboard` | dashboard statistics |
| `POST /api/jd/extract` | extract text from an uploaded JD file |
| `POST /api/jd/validate` | validate a JD and preview sections and skills |
| `POST /api/screenings` | create a draft screening |
| `POST /api/screenings/<id>/resumes` | upload resumes (multipart `files`) |
| `DELETE /api/screenings/<id>/resumes/<rid>` | remove a resume before screening |
| `POST /api/screenings/<id>/start` | start screening `{job_title, jd_text, top_n}` → 202 |
| `GET /api/screenings/<id>/progress` | progress |
| `GET /api/screenings/<id>/results[?scope=all]` | ranked candidates (Top N by default) |
| `PATCH /api/screenings/<id>/top-n` | change the shortlist size |
| `GET /api/screenings` | screening history |
| `DELETE /api/screenings/<id>` | delete a screening and its files |
| `GET /api/candidates`, `GET /api/candidates/<rid>` | candidates / candidate details |
| `GET /api/candidates/<rid>/file[?download=1]` | original resume |
| `GET /api/screenings/<id>/export/<csv,xlsx,pdf,zip>[?scope=all]` | exports |
| `GET/PUT /api/settings`, `POST /api/model/warmup` | settings, preload the model |

Every POST, PUT, PATCH and DELETE call must send the header `X-Requested-With: XMLHttpRequest` (CSRF protection).

---

## 4. Run in Google Colab

1. On your computer, build the ZIP with `python package_zip.py`, or zip the `resume_screening_app` folder yourself.
2. Open `Run_in_Colab.ipynb` in Colab (*File → Upload notebook*). For speed, choose *Runtime → Change runtime type → T4 GPU*.
3. Run the cells in order:
   1. **Get the project**: upload the ZIP, or point `DRIVE_PATH` to it in Google Drive.
   2. **Install dependencies** (Colab already has PyTorch).
   3. **Configure**: choose a password (strongly recommended). Optionally keep data and the model cache on Drive.
   4. **Start**: starts the app and prints a public `https://xxxx.trycloudflare.com` URL. It uses a Cloudflare *quick tunnel*: no account, token or credentials are needed or stored. The URL is random and changes every time you start it.
4. Open the URL and sign in with `admin` and the password you chose.
5. **Stop**: run the *Stop* cell (`cl.stop_all()`). This shuts down the server and closes the URL. Stopping or restarting the Colab runtime does the same.

The first screening downloads `BAAI/bge-large-en-v1.5` (≈1.3 GB) and `yashpwr/resume-ner-bert` (≈430 MB). With `PRELOAD_MODEL=1` (set in the notebook) the download starts as soon as the app starts. The Settings page shows when the model is loaded.

**Using your own copy of the model:** if you saved the model to Drive (for example with `model.save(...)`), set `os.environ["EMBEDDING_MODEL"] = "/content/drive/MyDrive/<folder>"` before starting. `SentenceTransformer` accepts a local folder in place of a Hub name.

---

## 5. Run on Windows 11

Requirements: Python 3.10–3.13 from python.org (the `py` launcher), and about 4 GB of free disk space for the models.

```powershell
cd resume_screening_app
powershell -ExecutionPolicy Bypass -File .\run_windows.ps1
```

The first run creates `.venv` and installs everything (CPU build of PyTorch). Then open <http://127.0.0.1:5000>. Press **Ctrl+C** to stop.

Manual alternative:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python app.py
```

`app.py` serves with **waitress**, a production WSGI server. To serve other machines on your network, set `$env:HOST = "0.0.0.0"` and `$env:APP_PASSWORD = "<a strong password>"` first.

### Linux server
```bash
pip install -r requirements.txt
APP_PASSWORD='<strong password>' gunicorn -w 1 --threads 8 -b 0.0.0.0:5000 "app:create_app()"
```
Use **one** worker process, because screenings run on an in-process background thread. Put it behind HTTPS (nginx or Caddy) and set `SESSION_COOKIE_SECURE=1`.

---

## 6. Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `APP_PASSWORD` | *(empty: no login)* | require a login for every page and API call |
| `APP_USERNAME` | `admin` | login user name |
| `SECRET_KEY` | auto-generated into `data/instance/` | Flask session key |
| `DATA_DIR` | `./data` | database, uploads, logs |
| `HOST` / `PORT` | `127.0.0.1` / `5000` | bind address |
| `EMBEDDING_MODEL` | `BAAI/bge-large-en-v1.5` | Hub name or local folder |
| `DEVICE` | `auto` | `auto`, `cpu` or `cuda` |
| `ENABLE_NER` | `1` | use `yashpwr/resume-ner-bert` for names |
| `PRELOAD_MODEL` | `0` | load the model in the background at start-up |
| `MAX_FILE_SIZE_MB` | `10` | per-file limit |
| `MAX_REQUEST_SIZE_MB` | `60` | per upload request (the browser sends files in batches) |
| `MAX_RESUMES_PER_SCREENING` | `500` | resource limit |
| `MAX_PDF_PAGES` | `40` | pages read per PDF |
| `MIN_JD_WORDS` | `30` | JD validation |
| `DRAFT_RETENTION_HOURS` | `24` | unstarted drafts (and their files) are deleted after this |

---

## 7. Security

* Only `.pdf`, `.docx` and `.txt` files are accepted. The file signature is checked (`%PDF`; ZIP header for DOCX; no binary data in TXT), and per-file and per-request size limits apply.
* Files are stored under random server-side names and served only by ID. Client paths never reach the filesystem (protects against path traversal). Original names go through `secure_filename` and are kept for display only.
* Uploaded files are never executed. Text extraction has page and character limits. A corrupted file fails on its own without affecting the rest of the batch.
* CSRF: mutating API calls require a custom header that cross-site requests cannot send.
* Security headers: CSP, `X-Content-Type-Options: nosniff`, `X-Frame-Options`, `Referrer-Policy`. TXT resumes are served in a sandbox.
* Optional login with a constant-time password check. Sessions use HttpOnly and SameSite cookies.
* No secrets in the code. Error responses never expose file paths or stack traces; details go to `data/logs/app.log`.
* Unstarted drafts and their files are cleaned up automatically. Deleting a screening removes its files.

---

## 8. Tests

```bash
pip install -r requirements-dev.txt
pytest -q                     # fast: a small stand-in encoder replaces only SentenceTransformer.encode
RUN_REAL_MODEL=1 pytest -q    # same tests with the real bge-large + NER models (downloads ~1.8 GB)
```

The suite covers the 16 required scenarios: one, many and folder uploads; invalid files; empty and valid JDs; 100 resumes; Top 5, Top 10 and Custom; fewer resumes than Top N; corrupted and scanned files; and CSV, Excel, PDF and ZIP exports. It also covers duplicates, removing files, CSRF, path-like IDs, login, page rendering and the dashboard. The test documents are synthetic and are used only by the tests.

---

## 9. Package as a ZIP

```powershell
python package_zip.py
```
This creates `resume_screening_app.zip` next to the project folder. It excludes `data/` (database, uploaded resumes, logs), virtual environments and caches, so no candidate data leaves your machine with it.
