# Advanced Agentic ATS

CPU-first, offline-capable applicant tracking system: resume ingestion, job management, hybrid retrieval (BM25 + dense, reciprocal rank fusion k=60), reranking, a decomposed weighted rubric, a six-agent state machine, evidence spans, human approval, offline evaluation and a safety suite.

## Quick start (Windows)

Terminal 1 (PowerShell, project folder):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:ATS_SECRET_KEY = "replace-with-at-least-32-random-characters"
python -m backend.app.seed
python -m uvicorn backend.app.main:app --reload
```

Open `http://127.0.0.1:8000/app/` and sign in with `recruiter@ats.demo` or `admin@ats.demo`, password `DemoPassw0rd!2026`.

- API docs: `http://127.0.0.1:8000/docs`
- Tests (second terminal, venv active): `python -m pytest -q`
- Stop the server: `Ctrl+C` in Terminal 1.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `ATS_SECRET_KEY` | required | JWT signing key (32+ chars) |
| `ATS_MODEL_BACKEND` | `auto` | `auto` uses cached MiniLM/cross-encoder if present, else the offline models; `pretrained` is strict; `local` forces offline |
| `ATS_RATE_LIMIT_PER_MIN` | 600 | Per-IP request limit |
| `ATS_RESUME_RETENTION_DAYS` | unset | Reports resumes past retention |

Optional neural models: `pip install -r requirements-ml.txt` (needs internet once to cache weights). Optional OCR: install Tesseract.

## Screens (`/app/`)

Overview, Roles, Candidates (upload, provenance), Shortlist (async run, explanation drawer, human decision), Model registry (+ model cards), Evaluation (ablations, CI, significance, safety suite), Audit and privacy (admin).

## Honest evaluation note

The seeded corpus is synthetic (12 roles, 64 resumes, two synthetic annotators, weighted kappa about 0.54). BM25 is already strong on it; hybrid + rerank gains about +0.8% nDCG@10 (not significant), so the brief's 10% pass line is **not met**. Re-test on real, human-labelled data. See `EVALUATION_REPORT.md` and `PDF_TRACEABILITY.md`.

The Streamlit dashboard (`frontend/app.py`) is legacy and optional.

## Legacy / manual setup



Python 3.11 and the existing `.venv` are expected.

```powershell
.venv\Scripts\Activate.ps1
```

Set a private JWT signing key in each development shell (keep it out of source control):

```powershell
$env:ATS_SECRET_KEY = "replace-with-at-least-32-random-characters"
```

Provision the first recruiter/admin account interactively. Password input is hidden and stored as an Argon2 hash:

```powershell
python -m backend.app.auth_cli
```

Start the API:

```powershell
python -m uvicorn backend.app.main:app --reload
```

Open `http://127.0.0.1:8000/docs`. Obtain a token at `POST /api/v1/auth/token` using OAuth form fields `username` (email) and `password`; click **Authorize** in Swagger and enter the bearer token. Candidate/job/model/ranking APIs require authentication. Candidate deletion and audit/retention inspection require an admin account.

Start the recruiter dashboard in a second PowerShell window:

```powershell
.venv\Scripts\Activate.ps1
$env:ATS_API_URL = "http://127.0.0.1:8000"
streamlit run frontend/app.py
```

The dashboard signs in through the API and supports JD creation/required-skill updates, PDF/DOCX resume upload, privacy-limited candidate listing, ranking, score/evidence review, human decision recording, model registry visibility, and admin audit viewing. Admins can permanently delete candidate data from the candidate panel after explicit confirmation.

## Google Colab notebooks

The five notebooks in `notebooks/` install from the lightweight `requirements-colab.txt`; model notebooks use `requirements-colab-ml.txt`. Each notebook clones this repository in Colab, validates its input, reports CPU/GPU availability, and writes generated artifacts under `/content/ats-artifacts`. The evaluation notebooks download the named models only when their cells are run; no model assets are downloaded in this Windows environment.

Open each notebook from its repository path with **Open in Colab**, then run cells top to bottom. Use a GPU runtime for notebooks 2, 3, and 5; notebook 1 and 4 work on CPU. Notebook 1 installs Tesseract in its Colab runtime and uses synthetic documents. Notebooks 2, 3, and 5 use the bundled, clearly labeled synthetic benchmark unless you deliberately replace it with a separately authorized dataset. Save/download artifacts before the temporary Colab runtime ends. No notebook needs ATS credentials or private candidate files.

`notebooks/fixtures/README.md` describes the generated synthetic labels. Notebook 5 records a Tesla T4 run over 12 synthetic queries and 96 candidates per query: Recall@50 was 0.859896 for BM25, 0.995833 for dense retrieval, and 0.936458 for hybrid RRF; hybrid plus cross-encoder reranking reached nDCG@10 of 1.000000. These rule-generated results are synthetic only, not human-labeled or production validation. Dense and hybrid prompt-injection sensitivity was not executed and needs a fresh model-backed run. The local measured BM25 smoke result is also reported separately in `EVALUATION_REPORT.md`.

## Retrieval models

BM25 mode is available without model downloads. Dense hybrid retrieval and cross-encoder reranking use CPU and load lazily, but the weights are optional and must be cached explicitly:

```powershell
python -m pip install -r requirements-ml.txt
```

Cache `sentence-transformers/all-MiniLM-L6-v2` and `cross-encoder/ms-marco-MiniLM-L-6-v2` in the Hugging Face cache before requesting hybrid retrieval/reranking. The application never downloads weights at startup and returns HTTP 503 if a requested local model is unavailable. `ATS_SECRET_KEY` must also be configured for tokens.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest -q
```

The test suite uses isolated SQLite databases. Current ranking integration tests exercise BM25 and deterministic injected model adapters; recorded model-backed metrics above use a synthetic fixture only. See the [Windows installation guide](INSTALLATION_WINDOWS.md), [security and privacy notes](SECURITY_PRIVACY.md), [ARCHITECTURE.md](ARCHITECTURE.md), [API.md](API.md), [DATABASE.md](DATABASE.md), [TESTING_REPORT.md](TESTING_REPORT.md), [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md), [DEMO_GUIDE.md](DEMO_GUIDE.md), [VIVA_PREPARATION.md](VIVA_PREPARATION.md), [PROJECT_AUDIT.md](PROJECT_AUDIT.md), [EVALUATION_REPORT.md](EVALUATION_REPORT.md), [PROJECT_REPORT_OUTLINE.md](PROJECT_REPORT_OUTLINE.md), and [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md). Generate a separate report without overwriting the existing copy with `python scripts/build_final_report.py --output FINAL_PROJECT_REPORT_VERIFICATION.docx`. Five notebooks are in `notebooks/`; model-backed cells may require external model downloads in Colab.
