# API Reference (Current)

The FastAPI interactive schema is available at `/docs` when the server is running.

Protected endpoints require `Authorization: Bearer <token>`. Obtain tokens via `POST /api/v1/auth/token` (OAuth form fields `username`=email and `password`). User accounts are provisioned interactively with `python -m backend.app.auth_cli`; there is no public registration route. Candidate deletion and audit/retention views require the `admin` role.

## Update saved job requirements

`PATCH /api/v1/jobs/{job_id}/requirements`

Use this when the JD description is too short or generic for heuristic extraction. The recruiter-provided list replaces the saved required skills and is recorded in extraction metadata and the audit log.

```json
{
  "required_skills": ["Python", "FastAPI", "SQL", "Git"]
}
```

The list must contain at least one nonblank, unique skill. Job creation also accepts `required_skills` explicitly; otherwise the system only extracts skills literally present in the description. A job title or inferred context is not treated as a skill requirement. The dashboard shows the saved skill list before a ranking run.

## Start a ranking run

`POST /api/v1/jobs/{job_id}/rankings`

Example BM25-only request that does not require model weights:

```json
{
  "retrieval_mode": "bm25",
  "rerank": false
}
```

For the full local-model path, use `"retrieval_mode": "hybrid"` and optionally `"rerank": true` (default). `rerank_top_k` is 1–100 (default 20). `weights` may override any of `required_skills`, `semantic_relevance`, `experience_relevance`, `education`, and `preferred_skills`; unspecified values retain the 0.35/0.25/0.20/0.10/0.10 defaults. Scores are normalized across criteria present in that job.

Response includes run ID, rank, normalized score, component breakdown, configured weights, retrieval/reranker names, actual resume evidence with source section/page IDs, and a `pending` human decision.

Each result also includes `matched_required_skills`, `missing_required_skills`, `pipeline_version`, and `model_versions` (BM25 implementation label, configured dense/cross-encoder model IDs when used, and the RRF constant). These fields are persisted and returned by `GET /api/v1/rankings/{run_id}`. A missing skill is never included in matched-skill evidence.

The result also includes its `retrieval_rank` and `rrf_score`. The explainable weighted score determines the primary order; the fused BM25/dense retrieval score breaks equal-score ties, with resume ID as the final stable tie-breaker.

## Read a run

`GET /api/v1/rankings/{run_id}` returns persisted results, evidence, and the six workflow stage traces. Failed runs retain a failed-stage trace and a `failed` status.

## Record a human review

`POST /api/v1/ranking-results/{result_id}/decision`

```json
{
  "decision": "needs_review",
  "comments": "Please verify the dates in the experience section."
}
```

Allowed decisions: `approved`, `rejected`, `needs_review`. This endpoint records a review event and audit log entry; it does not trigger an automated hiring action.

## Candidate deletion and retention

`GET /api/v1/resumes?limit=100&offset=0` lists authenticated recruiter-visible intake metadata. Contact details and extracted resume text are not returned by this list route; use `GET /api/v1/resumes/{resume_id}` for authorized detail review.

`DELETE /api/v1/resumes/{resume_id}` requires an admin bearer token. It removes the source file, parsed sections, cached embedding, associated ranking results/approvals, and resume row; the audit event remains without candidate text. Ranking runs and their aggregate agent traces remain.

`GET /api/v1/audit` (admin only) returns recent audit events; `limit` is 1–500. `GET /api/v1/privacy/retention` reports expired candidate count based on optional `ATS_RESUME_RETENTION_DAYS`. Retention reporting does not automatically delete candidates; explicitly review and delete records.

## Model availability

`retrieval_mode: hybrid` and reranking require the optional `sentence-transformers` package and local weights. Missing dependency/model files produce HTTP 503 with a clear message. Install `requirements-ml.txt` and cache the named model files explicitly before using those paths. No downloads happen at server startup.

## v2 endpoints
- `GET /api/v1/models/registry`, `GET /api/v1/models/registry/{id}/card`
- `POST /api/v1/jobs/{id}/rankings` (sync, 201), `POST /api/v1/jobs/{id}/rankings/async` (202 + status_url), `GET /api/v1/jobs/{id}/rankings`, `GET /api/v1/rankings/{run_id}`
- `POST /api/v1/ranking-results/{id}/decision` (reject/offer need >= 10-char rationale; offer admin-only), `GET /api/v1/ranking-results/{id}/approvals`
- `POST /api/v1/evaluation/run`, `POST /api/v1/evaluation/safety` (409 if not seeded)
- `GET /api/v1/stats`
