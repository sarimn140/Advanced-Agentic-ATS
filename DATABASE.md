# Database Guide

Storage is SQLite at `data/ats.db`, configured by `backend/app/database/database.py`. SQLAlchemy models are in `backend/app/database/models.py`. The application never resets or drops the configured database during startup.

## Tables

| Table | Purpose |
|---|---|
| `users` | Recruiter/admin identities and Argon2 password hashes |
| `jobs` | Job descriptions, extracted/manual skills, experience, education, status |
| `resumes` | Source file metadata, hash, extracted text, parser state |
| `resume_sections` | Page-level source text, page number, extraction method/confidence |
| `resume_embeddings` | JSON-serialized MiniLM vectors keyed by resume and model; content SHA-256 supports invalidation |
| `ranking_runs` | Job-level ranking execution and status/timestamps |
| `ranking_results` | Per-resume score, breakdown, evidence, and reviewer decision |
| `agent_traces` | Per-stage deterministic workflow checkpoints and duration |
| `approvals` | Reviewer decision history linked to ranking result and user |
| `audit_logs` | Actor-attributed candidate deletion, ranking, and review events |
| `model_registry` | Model name/version/task/provider/status and metadata JSON |

Source resume files are stored in `data/resumes/` using content hashes as filenames. The database records relative paths.

## Migration behavior

The startup initializer calls SQLAlchemy `create_all` for missing tables, then checks the legacy `jobs` table and adds five missing columns with SQLite `ALTER TABLE`. Existing rows and tables are retained. This is an additive one-off migration function, not Alembic or a versioned migration ledger. Its isolated regression test proves an existing job row survives the added-column migration. Back up the DB before future schema changes.

## Candidate deletion

Admin deletion removes dependent approvals, ranking results, cached vectors, parsed sections, and the resume row. Ranking runs and stage traces remain as aggregate history. The source file is renamed to a temporary sibling before the DB transaction; the operation restores it if the transaction fails and removes the staged file after commit. Audit logs retain actor and resume ID but not resume text. If filesystem cleanup fails after commit, the API returns `source_file_status: cleanup_failed` and the audit row records that state.

## Retention

Set `ATS_RESUME_RETENTION_DAYS` to a positive integer to enable an admin-only expired-candidate count. It is a report-only control; there is no scheduled purge. Explicit deletion is manual and auditable.
