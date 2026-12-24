# Development Progress

Updated: 4 December 2026

## Roadmap checklist

- [x] PDF/DOCX intake, scanned-page OCR, input validation, duplicate protection, resume sections and additive database migration.
- [x] JD extraction, explicitly supplied requirement overrides, jobs API, model registry API and audited job requirement updates.
- [x] BM25, optional MiniLM dense retrieval, RRF, optional cross-encoder reranking, weighted explainable scores, evidence provenance, missing-skill reporting and persisted ranking runs.
- [x] Embedding cache hashes the exact filtered model input, including separately stored candidate-name filtering; changes invalidate the derived embedding.
- [x] Ranking uses fused retrieval order as a tie-breaker; retrieval rank and RRF score are persisted and returned.
- [x] Six deterministic cooperating workflow components, fixed state machine, checkpoints, bounded execution, trace persistence and prompt-injection handling tests.
- [x] Authenticated recruiter/admin APIs, human decisions, audit events, candidate deletion, retention reporting and role-gated candidate management UI.
- [x] Streamlit recruiter interface for jobs, resume intake, candidates/rankings, human review, models and audit; spinner/error states and accessible dataframe descriptions.
- [x] Five Colab-oriented notebooks, lightweight/model requirements, synthetic fixtures, dataset checks, notebook validator and CPU-safe smoke script.
- [x] Evaluation methods for BM25/dense/hybrid/rerank, Recall@50, nDCG@10, MRR, bootstrap intervals, paired tests, p95 latency, optional cost estimates, descriptive exposure and injection sensitivity.
- [x] One measured local BM25 run on disclosed synthetic data; result artifact and limitations documented.
- [x] Windows setup, API/database/architecture/security/testing/evaluation/demo/viva documentation and formatted DOCX report generator/output.
- [ ] Execute Colab dense/hybrid/cross-encoder ablations; model files are intentionally not downloaded on the local CPU machine.
- [ ] Evaluate quality and fairness on an authorized human-labeled, appropriately governed dataset; none is available here.
- [ ] Perform owner-requested manual dashboard/browser acceptance after implementation phases; automated startup and tests do not replace it.
- [ ] Production hardening: versioned migrations, backups, scheduled retention, auth rate limits/password reset, concurrency/load testing and review of deletion cleanup failures.

## Current change set

The active uncommitted milestone adds reproducible synthetic evaluation/notebook tooling, strict dataset and model configuration validation, ranking provenance, genuine BM25/RRF tie ordering, exact-input embedding-cache invalidation, privacy-limited candidate listing and admin-only delete controls in the dashboard. The prompt-injection regression asserts only evidence present in its fixture. Existing user work remains untouched: `.agents/`, `.claude/`, and `backend/app/database/models.py.backup` are excluded from changes and commits.

The previously pushed ranking-data fix remains in `0f7b919`. Through the audited requirements endpoint, Job #2 was updated to `Python`, `FastAPI`, `SQL`, `Git`, and a new BM25 run #5 was created without overwriting previous runs or deleting candidate data. The new run reports Test Candidate at 75% required skills and 75% total score, matching Python/FastAPI/SQL and correctly listing Git as missing. OCR Test Candidate has the same 75% result; another candidate scores 25%. Read-only post-check: 2 jobs, 3 resumes, 5 sections, 5 ranking runs, 6 ranking results.

## Verification

- Full test suite: **42 passed**, one Starlette/httpx TestClient deprecation warning (4 December 2026).
- All five notebook files parse as nbformat JSON; every Python code cell compiles.
- Uvicorn started successfully; `/` and `/health` returned HTTP 200, and the additive schema initialization completed.
- Audited API update of Job #2 returned HTTP 200; new BM25 run #5 returned HTTP 201 with the expected 75% skill and total scores for Test Candidate and Git unmatched.
- Resume Processing (synthetic DOCX and OCR PDF) and Agentic ATS (in-memory SQLite) notebook smoke cells were executed locally without model downloads in the prior verification pass.
- Synthetic BM25 artifact records 12 queries × 96 generated candidates; Recall@50 0.8599 (bootstrap 95% interval 0.7307–0.9635), nDCG@10 0.9980 (0.9940–1.0000), MRR 1.0000 (1.0000–1.0000), p95 66.82 ms. These are synthetic-only measurements, not ATS quality results. Cost is unavailable.
- Dense/hybrid/cross-encoder evaluations have not been executed. Real pretrained model weights are unavailable locally; tests use injected lightweight adapters only for implementation plumbing.
- Browser-driven dashboard testing remains intentionally deferred.

## Git status and next actions

- Current branch: `master`, last pushed commit `0f7b919`; inspect current worktree and origin before milestone staging.
- Keep the three pre-existing environment/user files above unstaged. Exclude `.venv`, local SQLite data, secrets, caches and generated temporary outputs.
- Rerun the complete suite after the exact-input cache change, then run notebook checks, app startup check and `git diff --check`; review the full staged diff before committing.
- After the tested milestone is pushed, continue with any remaining feasible controls and documentation corrections. Manual dashboard acceptance waits until all implementation phases are done.
