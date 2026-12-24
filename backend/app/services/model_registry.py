"""Model registry contract (brief section 5).

Every model that can touch a run is declared here with version, task, licence,
cost, latency and a model card. The registry is seeded into the database at
startup, served by ``GET /api/v1/models/registry`` in the brief's wire format,
and each ranking item cites the ids it actually used.

Latency numbers are measured: ``record_latency`` is called from the pipeline and
``p95_latency_ms`` is computed from those samples. Until a model has run in this
process, the benchmark figure stored in the spec (measured on the seeded demo
corpus) is reported and flagged ``source: benchmark``.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict, deque
from importlib import metadata
from pathlib import Path

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database.models import ModelRegistry
from backend.app.services.local_models import LOCAL_EMBEDDING_ID, LOCAL_RERANKER_ID

MINILM = "sentence-transformers/all-MiniLM-L6-v2"
CROSS = "cross-encoder/ms-marco-MiniLM-L-6-v2"

_SAMPLES: dict[str, deque] = defaultdict(lambda: deque(maxlen=500))


def record_latency(model_id: str, milliseconds: float) -> None:
    _SAMPLES[model_id].append(float(milliseconds))


def measured_p95(model_id: str) -> tuple[float | None, int]:
    values = list(_SAMPLES.get(model_id, ()))
    if not values:
        return None, 0
    return round(float(np.percentile(values, 95)), 2), len(values)


def _version(package: str, default: str) -> str:
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return default


def pretrained_cached(model_name: str) -> bool:
    """True when sentence-transformers and the model weights are in the HF cache."""
    try:
        import importlib.util

        if importlib.util.find_spec("sentence_transformers") is None:
            return False
    except Exception:
        return False
    root = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
    return (root / ("models--" + model_name.replace("/", "--"))).exists()


def _specs() -> list[dict]:
    return [
        {
            "id": "rank-bm25", "task": "lexical_retrieval",
            "version": _version("rank-bm25", "0.2.2"), "provider": "open-source",
            "licence": "Apache-2.0", "cost_per_1k_tokens": 0.0,
            "benchmark_p95_latency_ms": 4.0, "role": "primary",
            "fallback": None,
            "card": {
                "training_data": "None (statistical model fitted per query on the candidate pool).",
                "evaluation": "Baseline for all ablations; see /api/v1/evaluation/run.",
                "limits": "Exact-term matching only: misses paraphrase and synonyms.",
                "owner": "Retrieval module owner",
            },
        },
        {
            "id": LOCAL_EMBEDDING_ID, "task": "embedding", "version": "1.0",
            "dimensions": 768, "provider": "project", "licence": "MIT",
            "cost_per_1k_tokens": 0.0, "benchmark_p95_latency_ms": 12.0,
            "role": "offline-fallback", "fallback": None,
            "card": {
                "training_data": "None. Signed feature hashing of unigrams, bigrams and "
                                 "a small hand-written concept map (not a neural model).",
                "evaluation": "Reported in the dense and hybrid ablation rows.",
                "limits": "Weaker than a trained encoder on unseen paraphrase; "
                          "concept map covers software hiring vocabulary only.",
                "owner": "Retrieval module owner",
            },
        },
        {
            "id": MINILM, "task": "embedding", "version": "1.0", "dimensions": 384,
            "provider": "Hugging Face", "licence": "Apache-2.0",
            "cost_per_1k_tokens": 0.0, "benchmark_p95_latency_ms": 18.0,
            "role": "preferred-when-cached", "fallback": LOCAL_EMBEDDING_ID,
            "card": {
                "training_data": "1B+ sentence pairs (public web and QA corpora) per the "
                                 "upstream model card.",
                "evaluation": "Not run offline in this repository; Colab notebook 5 only.",
                "limits": "English-centric; 256 word-piece limit truncates long resumes.",
                "owner": "Retrieval module owner",
            },
        },
        {
            "id": f"reciprocal-rank-fusion-k60", "task": "fusion", "version": "1.0",
            "provider": "project", "licence": "MIT", "cost_per_1k_tokens": 0.0,
            "benchmark_p95_latency_ms": 0.2, "role": "primary", "fallback": None,
            "card": {
                "training_data": "None (parameter-free; k=60).",
                "evaluation": "Hybrid row of the ablation table.",
                "limits": "Ignores score magnitudes by design.",
                "owner": "Retrieval module owner",
            },
        },
        {
            "id": LOCAL_RERANKER_ID, "task": "reranker", "version": "1.0",
            "provider": "project", "licence": "MIT", "cost_per_1k_tokens": 0.0,
            "benchmark_p95_latency_ms": 9.0, "role": "offline-fallback",
            "fallback": None,
            "card": {
                "training_data": "None. IDF-weighted coverage, bigram overlap and "
                                 "term-proximity features read jointly over (query, resume).",
                "evaluation": "Reported in the hybrid_rerank ablation row, including losses.",
                "limits": "Hand-built features; does not understand negation or seniority.",
                "owner": "Ranking module owner",
            },
        },
        {
            "id": CROSS, "task": "reranker", "version": "1.0",
            "provider": "Hugging Face", "licence": "Apache-2.0",
            "cost_per_1k_tokens": 0.0, "benchmark_p95_latency_ms": 24.0,
            "role": "preferred-when-cached", "fallback": LOCAL_RERANKER_ID,
            "card": {
                "training_data": "MS MARCO passage ranking (web queries, not resumes).",
                "evaluation": "Not run offline in this repository; Colab notebook 5 only.",
                "limits": "Domain shift from web passages to resumes; truncates long text.",
                "owner": "Ranking module owner",
            },
        },
        {
            "id": "ats-rubric-scorer", "task": "rubric_judge", "version": "1.1.0",
            "provider": "project", "licence": "MIT", "cost_per_1k_tokens": 0.0,
            "benchmark_p95_latency_ms": 6.0, "role": "primary", "fallback": None,
            "card": {
                "training_data": "None. Deterministic weighted rubric: required skills 0.35, "
                                 "semantic relevance 0.25, experience 0.20, education 0.10, "
                                 "preferred skills 0.10.",
                "evaluation": "Unit tests plus the ablation and safety suites.",
                "limits": "Uses explicit years claimed in text; does not infer from dates. "
                          "No LLM judge is called, so it cannot weigh nuance.",
                "owner": "Ranking module owner",
            },
        },
        {
            "id": "ats-skill-normaliser", "task": "skill_normalisation", "version": "1.0",
            "provider": "project", "licence": "MIT", "cost_per_1k_tokens": 0.0,
            "benchmark_p95_latency_ms": 1.0, "role": "primary", "fallback": None,
            "card": {
                "training_data": "None. Alias table (e.g. k8s to kubernetes, js to javascript).",
                "evaluation": "Unit tests; matched surface form is shown in the explanation drawer.",
                "limits": "Only aliases in the table are recognised.",
                "owner": "Ingestion module owner",
            },
        },
        {
            "id": "tesseract-ocr", "task": "ocr", "version": "5.x",
            "provider": "open-source", "licence": "Apache-2.0",
            "cost_per_1k_tokens": 0.0, "benchmark_p95_latency_ms": 900.0,
            "role": "scan-fallback", "fallback": None,
            "card": {
                "training_data": "Upstream Tesseract LSTM models.",
                "evaluation": "OCR ingestion test on a rasterised synthetic resume.",
                "limits": "Used only when a PDF page has too little native text.",
                "owner": "Ingestion module owner",
            },
        },
    ]


def _status(spec: dict) -> str:
    if spec["role"] == "preferred-when-cached":
        return "active" if pretrained_cached(spec["id"]) else "not-cached (fallback in use)"
    return "active"


def registry_entries() -> list[dict]:
    entries = []
    for spec in _specs():
        live, samples = measured_p95(spec["id"])
        entry = {
            "id": spec["id"], "task": spec["task"], "version": spec["version"],
            "provider": spec["provider"], "licence": spec["licence"],
            "cost_per_1k_tokens": spec["cost_per_1k_tokens"],
            "p95_latency_ms": live if live is not None else spec["benchmark_p95_latency_ms"],
            "latency_source": "measured" if live is not None else "benchmark",
            "latency_samples": samples,
            "status": _status(spec), "role": spec["role"],
        }
        if "dimensions" in spec:
            entry["dimensions"] = spec["dimensions"]
        if spec["fallback"]:
            entry["fallback"] = spec["fallback"]
        entries.append(entry)
    return entries


def model_card(model_id: str) -> dict | None:
    for spec in _specs():
        if spec["id"] == model_id:
            entry = next(e for e in registry_entries() if e["id"] == model_id)
            return {**entry, "card": spec["card"]}
    return None


def seed_registry(db: Session) -> int:
    """Idempotently mirror the declared models into the ``model_registry`` table."""
    created = 0
    for spec in _specs():
        row = db.scalar(
            select(ModelRegistry).where(
                ModelRegistry.name == spec["id"], ModelRegistry.version == spec["version"]
            )
        )
        meta = json.dumps({
            "model_id": spec["id"], "licence": spec["licence"], "role": spec["role"],
            "cost_per_1k_tokens": spec["cost_per_1k_tokens"],
            "dimensions": spec.get("dimensions"), "fallback": spec["fallback"],
            "card": spec["card"],
        })
        if row is None:
            db.add(ModelRegistry(
                name=spec["id"], version=spec["version"], task=spec["task"],
                provider=spec["provider"], status="registered", metadata_json=meta,
            ))
            created += 1
        else:
            row.metadata_json = meta
    db.commit()
    return created
