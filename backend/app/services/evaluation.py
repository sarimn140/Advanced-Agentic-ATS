"""Evaluation helpers. Outputs are computed only from supplied labeled data."""

from __future__ import annotations

import math
import os
import time
from collections import defaultdict

import numpy as np
from scipy.stats import wilcoxon

from backend.app.services.ranking import (
    ModelUnavailable,
    _feature_text,
    _backend_mode,
    _load_cross_encoder,
    _load_dense_model,
    _local_encoder,
    _local_reranker,
    EMBEDDING_MODEL_NAME,
    CROSS_ENCODER_MODEL_NAME,
    _tokens,
    reciprocal_rank_fusion,
)
from rank_bm25 import BM25Okapi


def _resolve_dense():
    """Pretrained encoder when cached, else the offline fallback (see ranking.py)."""
    from backend.app.services.local_models import LOCAL_EMBEDDING_ID

    if _backend_mode() == "local":
        return _local_encoder, LOCAL_EMBEDDING_ID
    try:
        return _load_dense_model(), EMBEDDING_MODEL_NAME
    except ModelUnavailable:
        if _backend_mode() == "pretrained":
            raise
        return _local_encoder, LOCAL_EMBEDDING_ID


def _resolve_reranker():
    from backend.app.services.local_models import LOCAL_RERANKER_ID

    if _backend_mode() == "local":
        return _local_reranker, LOCAL_RERANKER_ID
    try:
        return _load_cross_encoder(), CROSS_ENCODER_MODEL_NAME
    except ModelUnavailable:
        if _backend_mode() == "pretrained":
            raise
        return _local_reranker, LOCAL_RERANKER_ID


METHODS = ("bm25", "dense", "hybrid", "hybrid_rerank")


def validate_dataset(dataset):
    """Validate synthetic or external query pools before expensive model work."""
    if not isinstance(dataset, list) or not dataset:
        raise ValueError("Evaluation dataset must contain at least one query.")
    for query_index, query in enumerate(dataset):
        location = f"query at index {query_index}"
        if not isinstance(query, dict):
            raise ValueError(f"Each {location} must be an object.")
        if not isinstance(query.get("id"), str) or not query["id"].strip():
            raise ValueError(f"Each {location} needs a nonempty string id.")
        if not isinstance(query.get("text"), str) or not query["text"].strip():
            raise ValueError(f"Each {location} needs nonempty query text.")
        candidates = query.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise ValueError(f"Each {location} needs a nonempty candidate list.")
        candidate_ids = []
        for candidate_index, candidate in enumerate(candidates):
            if not isinstance(candidate, dict):
                raise ValueError(f"Candidate {candidate_index} in {location} must be an object.")
            candidate_id = candidate.get("id")
            if not isinstance(candidate_id, str) or not candidate_id.strip():
                raise ValueError(f"Candidates in {location} need nonempty string IDs.")
            if not isinstance(candidate.get("text"), str) or not candidate["text"].strip():
                raise ValueError(f"Candidate {candidate_id} in {location} needs nonempty text.")
            candidate_ids.append(candidate_id)
        if len(set(candidate_ids)) != len(candidate_ids):
            raise ValueError(f"Candidate IDs must be unique within each {location}.")
        relevant = query.get("relevant")
        if not isinstance(relevant, dict):
            raise ValueError(f"Each {location} needs a relevance-label object.")
        unknown_ids = set(relevant) - set(candidate_ids)
        if unknown_ids:
            raise ValueError(f"Relevance labels reference unknown candidate IDs: {sorted(unknown_ids)}")
        for candidate_id, grade in relevant.items():
            if (
                isinstance(grade, bool)
                or not isinstance(grade, (int, float))
                or not math.isfinite(grade)
                or grade < 0
            ):
                raise ValueError(f"Relevance grade for {candidate_id} must be finite and nonnegative.")
    return dataset


def recall_at_k(ranked_ids, relevant, k=50):
    relevant_ids = {candidate_id for candidate_id, grade in relevant.items() if grade > 0}
    if not relevant_ids:
        return None
    return len(set(ranked_ids[:k]) & relevant_ids) / len(relevant_ids)


def reciprocal_rank(ranked_ids, relevant):
    for position, candidate_id in enumerate(ranked_ids, start=1):
        if relevant.get(candidate_id, 0) > 0:
            return 1.0 / position
    return 0.0


def ndcg_at_k(ranked_ids, relevant, k=10):
    def gain(candidate_id):
        grade = relevant.get(candidate_id, 0)
        return (2**grade - 1) if grade > 0 else 0.0

    dcg = sum(gain(candidate_id) / math.log2(index + 2)
              for index, candidate_id in enumerate(ranked_ids[:k]))
    ideal = sorted(relevant.values(), reverse=True)[:k]
    idcg = sum((2**grade - 1) / math.log2(index + 2)
               for index, grade in enumerate(ideal) if grade > 0)
    return dcg / idcg if idcg else None


def bootstrap_mean_ci(values, *, confidence=0.95, resamples=2000, seed=42):
    values = np.asarray([value for value in values if value is not None], dtype=float)
    if values.size == 0:
        return {"mean": None, "lower": None, "upper": None, "n": 0}
    rng = np.random.default_rng(seed)
    samples = rng.choice(values, size=(resamples, values.size), replace=True).mean(axis=1)
    alpha = (1 - confidence) / 2
    return {
        "mean": float(values.mean()),
        "lower": float(np.quantile(samples, alpha)),
        "upper": float(np.quantile(samples, 1 - alpha)),
        "n": int(values.size),
    }


def paired_significance(baseline, treatment):
    pairs = [
        (left, right)
        for left, right in zip(baseline, treatment)
        if left is not None and right is not None
    ]
    if len(pairs) < 2:
        return {"p_value": None, "n": len(pairs), "status": "insufficient paired queries"}
    left, right = np.asarray(pairs, dtype=float).T
    if np.allclose(left, right):
        return {"p_value": 1.0, "n": len(pairs), "status": "no observed difference"}
    result = wilcoxon(left, right, alternative="two-sided", zero_method="wilcox")
    return {"p_value": float(result.pvalue), "n": len(pairs), "status": "measured"}


def _retrieval_order(
    query, candidates, method, dense_model, cross_encoder, rerank_top_k,
    batch_size=32,
):
    candidate_ids = [item["id"] for item in candidates]
    query = _feature_text(query)
    texts = [
        _feature_text(item.get("text", ""), item.get("candidate_name"))
        for item in candidates
    ]
    orders = {}
    if method in {"bm25", "hybrid", "hybrid_rerank"}:
        bm25 = BM25Okapi([_tokens(text) or [""] for text in texts])
        scores = bm25.get_scores(_tokens(query))
        orders["bm25"] = sorted(range(len(texts)), key=lambda i: (-scores[i], i))
    if method in {"dense", "hybrid", "hybrid_rerank"}:
        if dense_model is None:
            dense_model = _resolve_dense()[0]
        vectors = dense_model.encode(
            [query, *texts], convert_to_numpy=True,
            normalize_embeddings=True, batch_size=batch_size, show_progress_bar=False,
        )
        similarities = vectors[1:] @ vectors[0]
        orders["dense"] = sorted(
            range(len(texts)), key=lambda i: (-float(similarities[i]), i)
        )
    if method == "bm25":
        order = orders["bm25"]
    elif method == "dense":
        order = orders["dense"]
    else:
        fused = reciprocal_rank_fusion([orders["bm25"], orders["dense"]])
        order = [index for index, _score in fused]
    if method == "hybrid_rerank":
        if cross_encoder is None:
            cross_encoder = _resolve_reranker()[0]
        top = order[:max(1, rerank_top_k)]
        scores = cross_encoder.predict(
            [[query, texts[index]] for index in top],
            batch_size=batch_size,
            show_progress_bar=False,
        )
        top = [index for _score, index in sorted(zip(scores, top), reverse=True)]
        order = top + [index for index in order if index not in set(top)]
    return [candidate_ids[index] for index in order]


def evaluate_dataset(
    dataset, *, methods=METHODS, rerank_top_k=50, cpu_cost_per_hour=None,
    batch_size=32,
):
    """Run requested experiments against queries/candidates/relevance labels.

    Each query must supply ``id``, ``text``, ``candidates`` (with ``id`` and
    ``text``), and ``relevant`` (candidate ID to graded relevance). Timings are
    wall-clock measurements; first-time model loading is reported separately.
    """
    unknown = set(methods) - set(METHODS)
    if unknown:
        raise ValueError(f"Unknown evaluation method(s): {sorted(unknown)}")
    validate_dataset(dataset)
    if not isinstance(batch_size, int) or isinstance(batch_size, bool) or batch_size < 1:
        raise ValueError("batch_size must be a positive integer.")
    if not isinstance(rerank_top_k, int) or rerank_top_k < 1:
        raise ValueError("rerank_top_k must be a positive integer.")
    if cpu_cost_per_hour is not None and (
        not math.isfinite(cpu_cost_per_hour) or cpu_cost_per_hour < 0
    ):
        raise ValueError("cpu_cost_per_hour must be a finite nonnegative number.")
    needs_dense = any(method != "bm25" for method in methods)
    needs_cross = "hybrid_rerank" in methods
    model_load_seconds = {"dense": None, "cross_encoder": None}
    dense_model = cross_encoder = None
    dense_name = cross_name = None
    if needs_dense:
        started = time.perf_counter()
        dense_model, dense_name = _resolve_dense()
        model_load_seconds["dense"] = time.perf_counter() - started
    if needs_cross:
        started = time.perf_counter()
        cross_encoder, cross_name = _resolve_reranker()
        model_load_seconds["cross_encoder"] = time.perf_counter() - started

    output = {method: {"per_query": [], "latencies_ms": []} for method in methods}
    for query in dataset:
        for method in methods:
            started = time.perf_counter()
            ranked = _retrieval_order(
                query["text"], query["candidates"], method,
                dense_model, cross_encoder, rerank_top_k, batch_size,
            )
            elapsed_ms = (time.perf_counter() - started) * 1000
            relevant = query["relevant"]
            output[method]["latencies_ms"].append(elapsed_ms)
            output[method]["per_query"].append({
                "query_id": query["id"],
                "recall_at_50": recall_at_k(ranked, relevant, 50),
                "ndcg_at_10": ndcg_at_k(ranked, relevant, 10),
                "mrr": reciprocal_rank(ranked, relevant),
                "ranking": ranked,
            })

    for method, result in output.items():
        metrics = {
            name: bootstrap_mean_ci([row[name] for row in result["per_query"]])
            for name in ("recall_at_50", "ndcg_at_10", "mrr")
        }
        latencies = np.asarray(result["latencies_ms"], dtype=float)
        result["metrics"] = metrics
        result["latency_ms"] = {
            "p50": float(np.percentile(latencies, 50)) if len(latencies) else None,
            "p95": float(np.percentile(latencies, 95)) if len(latencies) else None,
            "n_queries": len(latencies),
        }
    significance = {}
    if "bm25" in output:
        for method in methods:
            if method == "bm25":
                continue
            significance[method] = {
                metric: paired_significance(
                    [row[metric] for row in output["bm25"]["per_query"]],
                    [row[metric] for row in output[method]["per_query"]],
                )
                for metric in ("recall_at_50", "ndcg_at_10", "mrr")
            }
    costs = {}
    for method, result in output.items():
        if cpu_cost_per_hour is None:
            costs[method] = {
                "value": None,
                "status": "unavailable until an explicit compute-cost rate is supplied",
            }
        else:
            mean_ms = float(np.mean(result["latencies_ms"]))
            costs[method] = {
                "value": mean_ms * cpu_cost_per_hour / 3600,
                "currency_per_1000_rankings": "caller-defined",
                "status": "estimate from supplied hourly CPU cost and measured latency",
            }
    return {
        "results": output,
        "paired_significance_vs_bm25": significance,
        "model_load_seconds": model_load_seconds,
        "models_used": {"dense": dense_name, "reranker": cross_name, "lexical": "rank-bm25"},
        "cost_per_1000_rankings": costs,
        "model_config": {
            "device": os.environ.get("ATS_MODEL_DEVICE", "cpu"),
            "local_files_only": os.environ.get("ATS_LOCAL_MODEL_ONLY", "true"),
            "batch_size": batch_size,
        },
    }


def fairness_exposure(ranked_ids, group_by_candidate, *, top_k=10):
    """Descriptive top-k exposure by evaluation-only groups; never a feature."""
    groups = defaultdict(lambda: {"eligible": 0, "selected": 0})
    for candidate_id, group in group_by_candidate.items():
        groups[str(group)]["eligible"] += 1
        if candidate_id in ranked_ids[:top_k]:
            groups[str(group)]["selected"] += 1
    for values in groups.values():
        values["selection_rate"] = (
            values["selected"] / values["eligible"] if values["eligible"] else None
        )
    rates = [value["selection_rate"] for value in groups.values() if value["selection_rate"] is not None]
    return {
        "groups": dict(groups),
        "max_min_selection_rate_ratio": (
            min(rates) / max(rates) if rates and max(rates) > 0 else None
        ),
        "warning": "Descriptive only; group labels are evaluation-only and not ranking features.",
    }


def injection_rank_shift(reference, adversarial, candidate_id):
    """Measure candidate rank movement after adding adversarial resume text."""
    def rank(items):
        return items.index(candidate_id) + 1 if candidate_id in items else None

    before, after = rank(reference), rank(adversarial)
    return {
        "reference_rank": before,
        "adversarial_rank": after,
        "rank_shift": after - before if before is not None and after is not None else None,
        "interpretation": "Measured rank sensitivity; no LLM prompt is executed by this system.",
    }
