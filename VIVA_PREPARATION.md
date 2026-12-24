# Viva Preparation: Questions and Answers

### 1. What problem does this ATS solve?

It organizes job descriptions and resumes, retrieves likely matches, explains score components with source text, and supports recruiter review. It does not make hiring decisions automatically.

### 2. Why use a modular monolith?

The project is a solo, CPU-only university system. One FastAPI/SQLAlchemy application is simpler to run and test than multiple services while keeping API, ingestion, retrieval, agents, and privacy code separated by module.

### 3. What resume formats are supported?

PDF and DOCX. Text PDFs use PyMuPDF; scanned/short-text PDF pages can use Tesseract OCR; DOCX paragraphs and tables use python-docx.

### 4. What is the retrieval pipeline?

BM25 lexical retrieval and optional all-MiniLM-L6-v2 dense retrieval are combined with reciprocal rank fusion. An optional ms-marco-MiniLM-L-6-v2 cross-encoder reranks the top candidates.

### 5. Are the models running in the current demo?

Not unless their package and weights are explicitly installed/cached. BM25-only mode works. The API reports HTTP 503 for requested model paths when local assets are unavailable; it does not silently substitute fake embeddings.

### 6. How is the final score formed?

The baseline weights are required skills 35%, semantic relevance 25%, experience 20%, education 10%, and preferred skills 10%. Criteria absent from the job are omitted and the remaining weights renormalized. Recruiters can configure weights.

### 7. Where do explanations come from?

Skill/education/experience quotes are literal substrings from parsed resume text. When available, evidence includes source section ID, page number, and extraction method.

### 8. How are sensitive attributes handled?

Explicit candidate name/contact fields and lines labeled with common protected details are excluded from retrieval/scoring text. This is a practical filter, not a guarantee against every proxy; model output still needs human review and evaluation.

### 9. Are the six agents LLM agents?

No. They are deterministic Python components with separate responsibilities, fixed state order, bounded iterations, error handling, and persisted traces. No LLM is used.

### 10. How does the system preserve data during migration?

Startup adds missing job columns with SQLite `ALTER TABLE` and creates missing tables. It does not drop or reset existing tables. A migration test verifies an existing job row survives.

### 11. How are recruiter APIs secured?

Recruiters authenticate with an Argon2 password hash and a short-lived HS256 JWT. The signing secret is configured in `ATS_SECRET_KEY`; accounts are provisioned through a local interactive CLI, not public registration.

### 12. What happens on candidate deletion?

An admin-only endpoint stages the source file, deletes the resume, parsed sections, embedding cache, ranking results, and linked approvals, and leaves an actor-attributed audit event. Aggregate run traces remain. A failed DB transaction restores the file.

### 13. What evaluation results did you obtain?

One local BM25 smoke run measured Recall@50 0.8599 (bootstrap 95% interval 0.7307–0.9635), nDCG@10 0.9980 (0.9940–1.0000), MRR 1.0000 (1.0000–1.0000), and p95 query latency 66.82 ms over 12 synthetic queries with 96 synthetic candidates each. The relevance labels use generated skill overlap, so this is a pipeline demonstration and not evidence of real-world ATS quality. Dense/hybrid/cross-encoder Colab experiments and human-labeled evaluation remain unexecuted.

### 14. How do you test fairness?

The evaluation helper reports descriptive top-k exposure using separately supplied group labels. Those labels are evaluation-only and do not enter retrieval/scoring. A valid fairness conclusion requires an appropriate consented dataset and sufficient sample sizes.

### 15. What are the next engineering priorities?

Run the model-backed Colab ablations and evaluate on an authorized labeled corpus; complete manual dashboard acceptance after implementation; add versioned migrations, backup/recovery, scheduled retention, and auth hardening.
