# Project Audit

Audit date: 4 December 2026. This document began as an initial audit and now records the implementation state after ranking, agent, privacy, frontend, evaluation, and ranking-data correction milestones. Historical observations below are labeled where needed; current limitations and deliverables are summarized in the latest sections.

## Repository and Git state

- Branch: `master`, tracking `origin/master`.
- Current remote history includes the resume/JD ingestion, hybrid ranking, agent workflow, privacy, dashboard, and evaluation milestones. See `git log` for the exact commit list.
- Existing JD changes were preserved and later reviewed/committed as the JD milestone. The local `.agents/` and `.claude/` environment skill links and `backend/app/database/models.py.backup` are pre-existing user/environment files; they remain untouched and must not be staged as project deliverables.
- The current repository includes a FastAPI backend, SQLAlchemy database/models, PDF/DOCX parser and persistence service, JD API/extractor, retrieval/ranking services, agents, auth/privacy APIs, Streamlit frontend, tests, five notebooks, and project documentation.
- Local `data/ats.db` exists. Its records are user data and must not be deleted or reset.

## Implemented and verified

- FastAPI app with root/health endpoints and resume upload/detail endpoints.
- PDF text extraction with per-page provenance and confidence; scanned pages use Tesseract OCR when native text is short.
- DOCX paragraph/table extraction, input size/extension/signature checks, SHA-256 duplicate detection, and transactional resume persistence.
- SQLAlchemy models for users, jobs, resumes/sections/embedding cache, ranking runs/results, agent traces, approvals, audit logs, and model registry.
- Heuristic JD extraction for title, skills, experience, education, and bullet responsibilities; job create/list/detail and explicit requirements update handlers use Pydantic validation and audit changes.
- Additive startup migration for five job columns was already present. It checks existing columns and uses `ALTER TABLE`; it does not drop or recreate existing tables.
- Baseline test run: 7 passed, 5 failed. All resume ingestion tests passed. Failures were the FastAPI skill assertion and four API tests returning 404 (including the list/detail test failing downstream because creation returned 404).

## Broken at audit start and corrected

- The jobs router was defined but not included in `backend/app/main.py`, making all `/api/v1/jobs` requests 404. The router is now registered.
- Skill matching used a right boundary that rejected `.`. Therefore `FastAPI.` did not match the vocabulary item `fastapi`. The boundary now permits punctuation while still blocking adjacent alphanumeric/`+`/`#` characters.

## Incomplete or missing

- An authenticated Streamlit recruiter dashboard integrates job create/listing and explicit required-skill updates, resume upload, privacy-limited candidate listing, ranking/evidence review, decision recording, model registry, and admin audit endpoints. Admin candidate deletion is exposed with explicit confirmation. Job archive controls remain incomplete. Manual/browser end-to-end testing is deferred by owner instruction.
- Persistent model registry list/register endpoints are implemented at `/api/v1/models`.
- Candidate ranking endpoints and persistence now exist. BM25, configurable MiniLM dense retrieval, RRF, optional cross-encoder reranking, configurable explainable scoring, source-section evidence, missing-required-skill identification, pipeline/model provenance, retrieval traces, retrieval-order tie-breaking, and persisted retrieval rank/RRF score are implemented. BM25-only mode works without model files.
- Explicit candidate names, emails, phone numbers, contact fields, and lines containing protected-attribute details are removed from ranking/retrieval feature text. Evidence quotes still come from the original parsed resume sections.
- Optional sentence-transformers package and model weights are not installed/cached in the current `.venv`; hybrid dense and cross-encoder paths are tested with deterministic injected encoders but require explicit local model setup to run real pretrained inference.
- Six deterministic specialized components run through a fixed bounded state machine and persist stage traces/checkpoints; they are explicitly not autonomous LLM agents. Resume/JD text is treated as data and no generative prompt is run.
- Bearer authentication now protects recruiter APIs; human decisions create an `Approval` and actor-attributed audit event. Admin-only candidate deletion, audit listing, and retention-expiry reporting are implemented. Retention reporting is manual and there is no scheduled purge; auth secret rotation, rate limiting, and role administration beyond the CLI remain future work.
- Schema migration is an ad-hoc additive startup check, not a versioned/reversible migration system. The legacy jobs migration has an isolated data-preservation test; the new embedding-cache table is created additively by SQLAlchemy `create_all`.
- Five Colab-oriented notebooks, split lightweight/ML requirements, a reproducible synthetic evaluation fixture, dataset validation, and a metrics/ablation harness exist. Only local BM25 on synthetic labels has been measured; no real-world quality/fairness or model-backed Colab results exist; see `EVALUATION_REPORT.md`.
- README, architecture, API, database, setup, testing, audit, evaluation-status, limitations, demo, viva, and progress documentation exist. A formatted DOCX final report and reproducible generator are present.
- `requirements.txt` includes `rank-bm25`; optional local model requirements and separate Colab requirements are declared. Neither pretrained model weights nor the optional package is installed in the current `.venv`.

## Data and safety notes

- The database path is `data/ats.db`; resume files are stored under `data/resumes/`.
- No database deletion or reset was performed. Existing database contents were inspected after additive schema creation.
- Latest read-only local SQLite inspection (4 December 2026): 2 jobs, 3 resumes, 5 resume sections, 5 ranking runs, and 6 ranking results. Through the audited requirements endpoint, Job #2 was updated to the recruiter-provided `Python`, `FastAPI`, `SQL`, `Git` list and a new BM25 run #5 was added; prior runs and candidate records remain intact. Test Candidate and OCR Test Candidate each scored 75% required skills and total score, with Git correctly listed as missing. This was an intentional, auditable additive update; no database reset or candidate deletion occurred.
- Do not commit SQLite files, resume files, `.venv`, secrets, or generated artifacts.
- Resume name/email extraction is heuristic and should not be used as a ranking feature. Hiring recommendations must remain reviewable and subject to human approval.

## Current next steps

1. Continue automated API, ranking, notebook, migration, startup, and documentation validation; keep browser-driven acceptance deferred until implementation phases are complete.
2. Consider versioned migrations, backup/restore, concurrency handling, scheduled retention, job archive controls, and auth hardening as scope permits.
3. Run dense/hybrid/cross-encoder ablations in Colab and evaluate on a valid consented labeled dataset before claiming real-world quality or fairness.
4. Review university-specific submission requirements and update report cover details if needed.
