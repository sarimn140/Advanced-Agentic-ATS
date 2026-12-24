# Testing Report

Latest complete run (5 December 2026): `.venv\Scripts\python.exe -m pytest -q` — **46 passed, 0 failed, 0 skipped**, with one Starlette/httpx TestClient deprecation warning. The warning does not fail the suite. Notebook validation found five local notebook files and compiled all 29 Python code cells successfully. Uvicorn startup and the root/health endpoints returned HTTP 200 during an earlier local startup smoke check.

## Automated coverage

- PDF/DOCX parsing, OCR path, upload validation, duplicate detection, provenance and persistence.
- JD skills/experience extraction, job create/list/detail, explicit overrides, validation, and model registry authentication, payload validation, duplicate handling, and database persistence.
- Additive SQLite migration against a legacy schema while preserving its existing job row.
- BM25 ranking, RRF, retrieval-order tie-breaking, dense embedding/cache plumbing and content invalidation, cross-encoder plumbing, score weights, literal evidence/source sections, missing-skill reporting, and run/result persistence.
- Six agent trace order, completed and failed workflow states, required human review, and injection-text regression checks.
- JWT login, bearer/role controls, candidate list data minimization, deletion/dependent cleanup, path safety, audit and retention endpoints.
- Recall@k, nDCG, MRR, bootstrap intervals, paired-test availability, BM25-only evaluation, descriptive group exposure, rank-shift helpers, and dense encoder lazy-loading regression coverage.
- Five notebook JSON files and every Python code cell validate; Resume Processing (synthetic DOCX and OCR PDF) and Agentic ATS workflow notebook cells have been smoke-executed without downloading models.

## Not run or not measured

- Real MiniLM/cross-encoder inference: optional package/weights are not available locally; notebook model runs remain for Colab.
- Manual browser-driven dashboard acceptance: deferred until implementation phases are complete.
- Real-world ranking quality, fairness conclusions, prompt-injection safety conclusions, model-backed latency, and cost: no governed labeled dataset or compute cost rate is available. The measured synthetic BM25 smoke output is disclosed separately in `EVALUATION_REPORT.md` and is not evidence of real-world performance.
- Production security review, concurrent-load testing, scheduled retention purge, and deployment hardening.
