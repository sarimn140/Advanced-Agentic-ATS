# Known Limitations

- MiniLM and cross-encoder pretrained inference is implemented lazily on CPU but has not run in this environment because optional weights/package are unavailable. No model is downloaded automatically.
- No human-labeled evaluation set is supplied. A synthetic benchmark is included for execution checks; it cannot establish ranking effectiveness or fairness. Real-dataset latency, significance, and costs remain unavailable.
- The recruiter dashboard is Streamlit and manual/browser-driven end-to-end testing is deferred. Job editing is limited to required-skill changes; job archive controls are not yet available. Candidate listing and admin deletion controls are integrated, but browser acceptance remains pending.
- Workflow agents are deterministic Python components, not autonomous LLM agents. The critic validates outputs; it does not independently reason with a generative model.
- Experience and education extraction are heuristic. Resume timelines are not converted into total years. Scores are decision support and require human review.
- Protected/contact detail filtering removes explicit labels/lines and common contact strings; it cannot guarantee removal of every proxy or implicit sensitive attribute. Never use this system as an automated hiring decision.
- Retention is admin report-only; no automatic purge or configurable audit-log retention task exists.
- User provisioning uses an interactive local CLI. Tokens are short-lived (60 minutes), but token refresh, password reset, rate limiting, lockout, and audit of failed logins are not implemented.
- SQLite startup migrations are additive but ad hoc, not versioned with Alembic. Production DB backup/recovery, multi-process embedding cache concurrency, and schema rollback are not implemented.
- Data deletion is tested on temporary DB/files. A filesystem cleanup failure after database commit is reported and audited but requires manual cleanup of the staged file.
- No saved screenshots or generated evaluation charts are included.
- Dense, hybrid, and cross-encoder Colab experiments have not been executed. Only the local synthetic BM25 condition has a measured output artifact.

## v2 additions
- Evaluation labels are synthetic; do not make real-world claims from them.
- Offline embedding/reranker are non-neural fallbacks; install `requirements-ml.txt` for MiniLM and cross-encoder.
- Streamlit frontend is legacy; the primary UI is `/app/`.
