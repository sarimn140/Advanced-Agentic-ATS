# Brief-to-code traceability

| Brief requirement | Implementation | Test |
|---|---|---|
| BM25 + dense + RRF (k=60) | `backend/app/services/ranking.py` | `tests/unit/test_ranking.py`, `test_brief_compliance.py` |
| Reranker | `ats-feature-reranker` (offline) or cross-encoder MiniLM if cached | `test_brief_compliance.py` |
| Weighted rubric (0.35/0.25/0.20/0.10/0.10) | `ats-rubric-scorer` in `ranking.py` | `test_ranking.py` |
| 6-agent state machine, max 6 iterations | `backend/app/agents/` + traces in run detail | `test_brief_compliance.py` |
| Evidence spans with model ids | `matched_as`, page/section, `model_versions` | `test_brief_compliance.py` |
| Model registry + cards | `services/model_registry.py`, `GET /api/v1/models/registry` | `test_brief_compliance.py` |
| Human approval, gated decisions | `api/rankings.py` (reject/offer need rationale, offer admin-only) | `test_brief_compliance.py` |
| Async contract | `POST /jobs/{id}/rankings/async` returns 202 + status_url | `test_brief_compliance.py` |
| Offline evaluation, ablations, CI, Wilcoxon | `services/evaluation_suite.py`, `POST /api/v1/evaluation/run` | `test_brief_compliance.py` |
| Safety: name swap, protected attributes, injection, erasure | `run_safety`, `POST /api/v1/evaluation/safety` | `test_brief_compliance.py` |
| Privacy, audit, retention | `api/audit`, `api/stats.py`, lockout in `api/auth.py` | existing suite |
| Seeded offline data | `python -m backend.app.seed` | `test_brief_compliance.py` |

## Known deviations
- Offline dense/reranker models are feature-hashing and lexical-feature models, not neural. Neural models are used automatically when cached.
- Labels are synthetic; the 10% nDCG pass line is not met (see `EVALUATION_REPORT.md`).
