# Evaluation Report

Status: evaluation harness and a deterministic synthetic benchmark are implemented. **No real-world ranking-quality results are available.** A local BM25 smoke run and a separate Colab model-backed run have been recorded on synthetic data only.

## Why results are unavailable

- No human-labeled resume/job query set is present in this repository. The bundled labels are generated from a disclosed skill-overlap rule and are not pooled human judgments.
- The optional MiniLM and cross-encoder packages/weights are not installed/cached in the current environment.
- The CPU hardware's measured ranking latency and any agreed electricity/compute charge have not been supplied.
- No real protected-group dataset exists, so synthetic group exposure must not be interpreted as demographic evidence or a fairness assessment.

## Measured synthetic BM25 smoke run

Reproduced with `.venv\\Scripts\\python.exe scripts\\run_synthetic_bm25.py`. The latest saved run is `notebooks/fixtures/outputs/bm25_local_measured.json` and used 12 queries with 96 synthetic candidates per query. It measured Recall@50 **0.8599** (bootstrap 95% interval **0.7307–0.9635**), nDCG@10 **0.9980** (95% interval **0.9940–1.0000**), MRR **1.0000** (95% interval **1.0000–1.0000**), and p95 query latency **66.82 ms** on the recorded local runtime. The cost estimate is unavailable because no compute-hour price was supplied. These unusually favorable synthetic metrics reflect the constructed skill-overlap task and must not be represented as candidate-ranking quality.

The confidence intervals summarize only the 12 generated synthetic queries; they do not fix dataset validity or establish statistical generalization.

## Recorded Colab synthetic run

Notebook 5 records a Tesla T4 run over the same 12 queries and 96 synthetic candidates per query (1,152 rule-generated relevance labels). Recorded Recall@50 was **0.859896** for BM25, **0.995833** for Dense, and **0.936458** for Hybrid. Hybrid + Cross-Encoder nDCG@10 was **1.000000**. These are synthetic benchmark measurements, not human-labeled validation, production ATS accuracy, or evidence of fairness.

The recorded BM25 retrieval-text injection sensitivity experiment completed for 12/12 queries. The Dense and Hybrid injection sensitivity experiments did **not** execute in that run: the notebook passed `None` to the evaluation helper, which attempted `.encode()` on it. The helper now obtains the configured dense encoder when none is injected, with a deterministic regression test. The Dense and Hybrid 12-query experiments still need a fresh model-backed execution before results can be reported. The recorded synthetic privacy deletion check used an isolated temporary SQLite database and file; candidate/source deletion passed and its audit record remained.

## Implemented measurements

`backend/app/services/evaluation.py` supports:

- BM25, dense MiniLM, hybrid RRF, and hybrid plus top-k cross-encoder ranking.
- Recall@50, nDCG@10, MRR, bootstrap percentile confidence intervals, and paired Wilcoxon tests when paired queries are sufficient.
- p50/p95 wall-clock query latency and model-load duration.
- Cost per 1,000 rankings as an explicitly labeled estimate only when the caller supplies a CPU cost per hour; otherwise cost remains unavailable.
- Evaluation-only top-k group exposure and adversarial resume-text rank movement. Protected-group labels are not accepted by retrieval or scoring APIs.
- Candidate deletion regression coverage uses an isolated temporary SQLite DB and temporary file; it does not touch the real ATS database.

## Dataset format

Provide a consented, de-identified JSON file outside version control and set `ATS_EVAL_DATASET` to its path. It must contain a list of queries:

```json
[
  {
    "id": "query-001",
    "text": "Python API engineer",
    "candidates": [
      {"id": "candidate-001", "text": "De-identified resume text"}
    ],
    "relevant": {"candidate-001": 2}
  }
]
```

Relevance grades are numeric, with 0 or omission meaning not relevant. Optional evaluation-only group labels belong in a separate file configured by `ATS_EVAL_GROUPS`; do not include them in candidate text or ranker input. Small sample sizes should be reported with wide/unstable intervals and no unsupported significance claims.

## Reproduce

Open the retrieval, reranking, and evaluation notebooks present under `notebooks/` after providing the dataset and model weights. Notebook 5 installs declared dependencies through `requirements-colab-ml.txt` (which includes `requirements-colab.txt`) and chooses a relevant synthetic candidate for the injection sensitivity example. It does not require a separate candidate-ID environment variable. Recorded notebook outputs are labeled synthetic; new model-backed injection results require a fresh run.

## Update: seeded ablation (v2)

Corpus: 12 roles x 64 synthetic resumes, seed 2026, two synthetic annotators (weighted kappa 0.544).
nDCG@10: BM25 0.877, dense 0.841, hybrid 0.864, hybrid + rerank 0.884 (+0.77%, p = 0.24).
The brief's pass line (>= 10% gain, p < 0.05) is **not met**. BM25 is already strong on this small, vocabulary-rich synthetic set. Re-test on real, human-labelled data. Reproduce via `POST /api/v1/evaluation/run` or the Evaluation screen.
