import pytest
import sys
from types import SimpleNamespace

from backend.app.services.evaluation import (
    bootstrap_mean_ci,
    evaluate_dataset,
    fairness_exposure,
    injection_rank_shift,
    ndcg_at_k,
    paired_significance,
    recall_at_k,
    reciprocal_rank,
    validate_dataset,
)
from backend.app.services import ranking
from backend.app.services import evaluation


def test_retrieval_metrics_use_labeled_relevance():
    relevant = {"a": 2, "b": 1}
    ranked = ["x", "a", "b"]
    assert recall_at_k(ranked, relevant, 2) == 0.5
    assert reciprocal_rank(ranked, relevant) == 0.5
    assert 0 < ndcg_at_k(ranked, relevant, 3) < 1


def test_bootstrap_ci_and_paired_significance_report_sample_support():
    ci = bootstrap_mean_ci([0.2, 0.4, 0.6], resamples=500)
    assert ci["n"] == 3
    assert ci["lower"] <= ci["mean"] <= ci["upper"]
    assert paired_significance([1.0], [0.0])["p_value"] is None
    assert paired_significance([0.2, 0.3], [0.2, 0.3])["p_value"] == 1.0


def test_bm25_ablation_runs_without_model_weights_and_marks_cost_unavailable():
    dataset = [{
        "id": "job-1",
        "text": "python api engineer",
        "candidates": [
            {"id": "a", "text": "Python developer building APIs"},
            {"id": "b", "text": "Landscape photography"},
        ],
        "relevant": {"a": 2},
    }]
    result = evaluate_dataset(dataset, methods=("bm25",))
    assert result["results"]["bm25"]["per_query"][0]["ranking"][0] == "a"
    assert result["results"]["bm25"]["latency_ms"]["p95"] is not None
    assert result["results"]["bm25"]["metrics"]["mrr"]["mean"] == 1.0
    assert result["cost_per_1000_rankings"]["bm25"]["value"] is None


@pytest.mark.parametrize("method", ["dense", "hybrid"])
def test_injection_retrieval_loads_encoder_when_not_passed(monkeypatch, method):
    import numpy as np

    class TinyEncoder:
        def encode(self, texts, **_kwargs):
            return np.asarray([[1.0, 0.0], [0.0, 1.0], [1.0, 0.0]])

    encoder = TinyEncoder()
    monkeypatch.setattr(evaluation, "_load_dense_model", lambda: encoder)
    candidates = [
        {"id": "candidate-a", "text": "python developer"},
        {"id": "candidate-b", "text": "backend engineer"},
    ]

    ranked = evaluation._retrieval_order(
        "python engineer", candidates, method, None, None, 2
    )
    assert set(ranked) == {"candidate-a", "candidate-b"}
    if method == "dense":
        assert ranked == ["candidate-b", "candidate-a"]


def test_fairness_and_injection_tools_are_explicitly_descriptive():
    fairness = fairness_exposure(
        ["candidate-a", "candidate-c"],
        {"candidate-a": "group-1", "candidate-b": "group-1", "candidate-c": "group-2"},
        top_k=2,
    )
    assert fairness["groups"]["group-1"]["selection_rate"] == 0.5
    assert fairness["groups"]["group-2"]["selection_rate"] == 1.0
    assert "not ranking features" in fairness["warning"]

    shift = injection_rank_shift(["a", "b"], ["b", "a"], "b")
    assert shift["rank_shift"] == -1
    assert "no LLM prompt" in shift["interpretation"]


def test_evaluation_rejects_empty_or_invalid_method_sets():
    with pytest.raises(ValueError, match="at least one query"):
        evaluate_dataset([], methods=("bm25",))
    with pytest.raises(ValueError, match="Unknown evaluation"):
        evaluate_dataset([{}], methods=("fake",))


def test_evaluation_dataset_validation_rejects_invalid_candidate_and_relevance_data():
    valid = [{
        "id": "job-1",
        "text": "python engineer",
        "candidates": [{"id": "candidate-1", "text": "Python developer"}],
        "relevant": {"candidate-1": 2},
    }]
    assert validate_dataset(valid) is valid

    invalid = [
        {**valid[0], "candidates": [valid[0]["candidates"][0]] * 2},
        {**valid[0], "relevant": {"missing": 1}},
        {**valid[0], "relevant": {"candidate-1": -1}},
        {**valid[0], "relevant": {"candidate-1": float("nan")}},
    ]
    for dataset in invalid:
        with pytest.raises(ValueError):
            validate_dataset(dataset)


def test_model_loaders_default_to_local_cpu_and_allow_explicit_colab_cuda(monkeypatch):
    calls = []

    def dense_constructor(model_name, **kwargs):
        calls.append(("dense", model_name, kwargs))
        return object()

    def cross_constructor(model_name, **kwargs):
        calls.append(("cross", model_name, kwargs))
        return object()

    fake_module = SimpleNamespace(
        SentenceTransformer=dense_constructor,
        CrossEncoder=cross_constructor,
    )
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_module)
    monkeypatch.delenv("ATS_MODEL_DEVICE", raising=False)
    monkeypatch.delenv("ATS_LOCAL_MODEL_ONLY", raising=False)
    monkeypatch.setattr(ranking, "_dense_model", None)
    monkeypatch.setattr(ranking, "_cross_encoder", None)

    ranking._load_dense_model()
    ranking._load_cross_encoder()
    assert calls[0][2]["device"] == "cpu"
    assert calls[0][2]["local_files_only"] is True
    assert calls[1][2]["device"] == "cpu"
    assert calls[1][2]["automodel_args"]["local_files_only"] is True

    calls.clear()
    monkeypatch.setenv("ATS_MODEL_DEVICE", "cuda")
    monkeypatch.setenv("ATS_LOCAL_MODEL_ONLY", "false")
    monkeypatch.setattr(ranking, "_dense_model", None)
    monkeypatch.setattr(ranking, "_cross_encoder", None)
    ranking._load_dense_model()
    ranking._load_cross_encoder()
    assert calls[0][2]["device"] == "cuda"
    assert calls[0][2]["local_files_only"] is False
    assert calls[1][2]["device"] == "cuda"
    assert calls[1][2]["automodel_args"]["local_files_only"] is False
