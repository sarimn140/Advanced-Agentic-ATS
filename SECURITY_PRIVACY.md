# Security and Privacy Notes

## Data flow and storage

Resume uploads are parsed by the local FastAPI process. Original files are stored below `data/resumes/`; extracted text, page sections, and candidate metadata are stored in SQLite at `data/ats.db`. The application does not send resume content to an external model provider. Optional sentence-transformer inference is local; the Colab notebooks default to generated synthetic profiles and should not be supplied private candidate records.

The candidate list endpoint omits email, phone, and extracted text. Authenticated detail and ranking endpoints can return resume content/evidence to recruiter accounts. Do not expose this development application on an untrusted network.

## Authentication and roles

- Accounts are provisioned with the local CLI; there is no public registration route.
- Passwords use Argon2 hashes. API bearer tokens are short-lived HS256 JWTs signed with `ATS_SECRET_KEY` (minimum 32 characters).
- Recruiter/admin roles protect candidate, job, model, and ranking APIs. Candidate deletion and audit/retention views require admin.
- Keep `.env`, signing secrets, user databases, and resume files outside Git. There is no token refresh, password reset, rate limiting, or login lockout.

## Ranking and responsible use

Ranking features filter candidate name/contact fields, common contact patterns, and lines explicitly labeled with sensitive personal details. This is a best-effort text filter; it cannot remove all proxies or infer protected status safely. Protected attributes are not ranking inputs. The system does not make automatic hiring decisions. Every new ranking result begins as `pending`, and a recruiter must record a decision for approval/rejection outcomes.

Resume/JD contents are treated as untrusted data. No generative LLM prompt is executed by the current workflow, so embedded instructions cannot trigger tool calls or override the state machine. Heuristic JD extraction can still mistake literal terms in adversarial or quoted text for requirements; recruiter-confirmed requirements should be reviewed before ranking.

## Audit, deletion, and retention

Ranking creation, manual requirement changes, human decisions, and candidate deletion create actor-attributed audit events. Candidate deletion removes the stored source file, resume, sections, cached embedding, ranking results, and linked approvals; ranking run traces and audit history remain. Deletion is admin-only and the source path is checked against the managed resume directory.

`ATS_RESUME_RETENTION_DAYS` enables an admin-only expired-record count. It does not schedule deletion. A failed filesystem cleanup after the database transaction is reported for operator follow-up. Back up the database before operational maintenance and review local privacy/legal obligations before using real candidate data.

## Model and notebook privacy

The local API defaults to CPU and `ATS_LOCAL_MODEL_ONLY=true`; it will not download weights at startup. An operator must intentionally install optional ML requirements and cache model weights. Colab setup installs notebook dependencies and model notebooks opt into downloads only when run there. Do not upload private resumes, secrets, or production SQLite files to Colab. The bundled dataset is synthetic and labeled with a simple skill-overlap rule.

This document describes current project controls, not a production security certification or legal compliance determination. A deployment requires a threat model, access review, secure secret management, retention/deletion policy, and security testing.
