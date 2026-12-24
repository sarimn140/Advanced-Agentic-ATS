"""Hybrid retrieval and evidence-based scoring for recruiter review.

The MiniLM and cross-encoder weights are optional, local-only models. No model
is downloaded implicitly. BM25 retrieval remains available as an explicit
lexical-only mode when model dependencies or files are unavailable.
"""

import hashlib
import json
import math
import os
import re
import time
from collections import defaultdict

import numpy as np
from rank_bm25 import BM25Okapi

from backend.app.database.models import ResumeEmbedding
from backend.app.services.local_models import (
    LOCAL_EMBEDDING_ID,
    LOCAL_RERANKER_ID,
    SKILL_ALIASES,
    LocalFeatureReranker,
    LocalHashEncoder,
)
from backend.app.services.model_registry import record_latency


EMBEDDING_MODEL_NAME = os.environ.get(
    "ATS_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
)
CROSS_ENCODER_MODEL_NAME = os.environ.get(
    "ATS_CROSS_ENCODER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2"
)
RANKING_PIPELINE_VERSION = "1.1.0"
RRF_K = 60
DEFAULT_WEIGHTS = {
    "required_skills": 0.35,
    "semantic_relevance": 0.25,
    "experience_relevance": 0.20,
    "education": 0.10,
    "preferred_skills": 0.10,
}
TOKEN_PATTERN = re.compile(r"[a-z0-9+#.]+", re.IGNORECASE)
PROTECTED_LINE = re.compile(
    r"\b(?:date of birth|birth date|born|age|gender|gender identity|sex|race|ethnicity|"
    r"religion|nationality|national origin|citizenship|marital status|disability|"
    r"sexual orientation|"
    r"pronouns|veteran status|pregnan(?:t|cy))\b",
    re.IGNORECASE,
)
CONTACT_LINE = re.compile(
    r"^\s*(?:e-?mail|phone|mobile|telephone|address|home address)\s*[:|]",
    re.IGNORECASE,
)
EMAIL_PATTERN = re.compile(r"\b[\w.+%-]+@[\w.-]+\.[A-Za-z]{2,}\b")
PHONE_PATTERN = re.compile(r"(?<!\w)(?:\+?\d[\d ().-]{7,}\d)(?!\w)")
_dense_model = None
_cross_encoder = None


class ModelUnavailable(RuntimeError):
    """An optional local model or its Python dependency is unavailable."""


def _model_device() -> str:
    """Default to CPU; Colab may opt into CUDA explicitly via environment."""
    return os.environ.get("ATS_MODEL_DEVICE", "cpu").strip() or "cpu"


def _models_local_only() -> bool:
    """Prevent implicit model downloads unless an operator opts in explicitly."""
    value = os.environ.get("ATS_LOCAL_MODEL_ONLY", "true").strip().casefold()
    return value not in {"0", "false", "no"}


def _tokens(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_PATTERN.findall(text or "")]


def _feature_text(text: str, candidate_name: str | None = None) -> str:
    if candidate_name:
        text = re.sub(re.escape(candidate_name), " ", text, flags=re.IGNORECASE)
    text = EMAIL_PATTERN.sub(" ", text)
    text = PHONE_PATTERN.sub(" ", text)
    eligible_lines = []
    for line in text.splitlines():
        if CONTACT_LINE.search(line) or PROTECTED_LINE.search(line):
            continue
        eligible_lines.append(line)
    return "\n".join(eligible_lines)


def ranking_text(resume) -> str:
    """Return feature text without explicit contact/protected-detail lines.

    Evidence is extracted separately from the unmodified resume text.
    """
    return _feature_text(resume.extracted_text or "", resume.candidate_name)


def _load_dense_model():
    global _dense_model
    if _dense_model is not None:
        return _dense_model
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise ModelUnavailable(
            "Dense retrieval requires sentence-transformers. Install the optional "
            "dependencies from requirements-ml.txt."
        ) from exc
    try:
        _dense_model = SentenceTransformer(
            EMBEDDING_MODEL_NAME,
            device=_model_device(),
            local_files_only=_models_local_only(),
        )
    except Exception as exc:
        raise ModelUnavailable(
            f"Local embedding weights for {EMBEDDING_MODEL_NAME} are unavailable. "
            "Download/cache them explicitly before requesting hybrid retrieval."
        ) from exc
    return _dense_model


def _load_cross_encoder():
    global _cross_encoder
    if _cross_encoder is not None:
        return _cross_encoder
    try:
        from sentence_transformers import CrossEncoder
    except ImportError as exc:
        raise ModelUnavailable(
            "Cross-encoder reranking requires sentence-transformers. Install the "
            "optional dependencies from requirements-ml.txt."
        ) from exc
    try:
        _cross_encoder = CrossEncoder(
            CROSS_ENCODER_MODEL_NAME,
            device=_model_device(),
            automodel_args={"local_files_only": _models_local_only()},
        )
    except Exception as exc:
        raise ModelUnavailable(
            f"Local reranker weights for {CROSS_ENCODER_MODEL_NAME} are unavailable. "
            "Download/cache them explicitly before requesting reranking."
        ) from exc
    return _cross_encoder


_local_encoder = LocalHashEncoder()
_local_reranker = LocalFeatureReranker()


def _backend_mode() -> str:
    """auto = pretrained when cached, else offline fallback; pretrained = strict;
    local = always the offline fallback."""
    value = os.environ.get("ATS_MODEL_BACKEND", "auto").strip().casefold()
    return value if value in {"auto", "pretrained", "local"} else "auto"


def _resolve_dense(encoder=None):
    """Return (encoder, model_id). Injected encoders keep the configured id."""
    if encoder is not None:
        return encoder, EMBEDDING_MODEL_NAME
    mode = _backend_mode()
    if mode == "local":
        return _local_encoder, LOCAL_EMBEDDING_ID
    try:
        return _load_dense_model(), EMBEDDING_MODEL_NAME
    except ModelUnavailable:
        if mode == "pretrained":
            raise
        return _local_encoder, LOCAL_EMBEDDING_ID


def _resolve_reranker(reranker=None):
    if reranker is not None:
        return reranker, CROSS_ENCODER_MODEL_NAME
    mode = _backend_mode()
    if mode == "local":
        return _local_reranker, LOCAL_RERANKER_ID
    try:
        return _load_cross_encoder(), CROSS_ENCODER_MODEL_NAME
    except ModelUnavailable:
        if mode == "pretrained":
            raise
        return _local_reranker, LOCAL_RERANKER_ID


def reciprocal_rank_fusion(rankings: list[list[int]], k: int = 60) -> list[tuple[int, float]]:
    """Fuse ranked lists of candidate indices using standard RRF."""
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, item_id in enumerate(ranking, start=1):
            scores[item_id] += 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))


def _cosine(left, right) -> float:
    denominator = float(np.linalg.norm(left) * np.linalg.norm(right))
    if denominator == 0:
        return 0.0
    return float(np.dot(left, right) / denominator)


def _dense_retrieve(query: str, resumes, texts, db, encoder=None, info=None):
    encoder, model_name = _resolve_dense(encoder)
    if info is not None:
        info["model"] = model_name
    started = time.perf_counter()
    cached: dict[object, np.ndarray] = {}
    missing = []
    hashes = {}
    for index, (resume, feature_text) in enumerate(zip(resumes, texts)):
        cache_key = resume.id if resume.id is not None else f"transient:{index}"
        # Hash the exact filtered text passed to the model. This also invalidates
        # vectors when a separately stored candidate name changes the filtering.
        digest = hashlib.sha256(feature_text.encode("utf-8")).hexdigest()
        hashes[cache_key] = digest
        row = db.query(ResumeEmbedding).filter_by(
            resume_id=resume.id, model_name=model_name
        ).one_or_none() if db is not None and resume.id is not None else None
        if row is not None and row.content_hash == digest:
            cached[cache_key] = np.asarray(json.loads(row.embedding_json), dtype=np.float32)
        else:
            missing.append((resume, cache_key, feature_text))

    if missing:
        vectors = encoder.encode(
            [feature_text for _resume, _key, feature_text in missing],
            convert_to_numpy=True,
            normalize_embeddings=True,
            batch_size=32,
            show_progress_bar=False,
        )
        for (resume, cache_key, _feature_text), vector in zip(missing, vectors):
            vector = np.asarray(vector, dtype=np.float32)
            cached[cache_key] = vector
            if db is not None and resume.id is not None:
                row = db.query(ResumeEmbedding).filter_by(
                    resume_id=resume.id, model_name=model_name
                ).one_or_none()
                if row is None:
                    row = ResumeEmbedding(
                        resume_id=resume.id,
                        model_name=model_name,
                        content_hash=hashes[cache_key],
                        dimensions=len(vector),
                        embedding_json=json.dumps(vector.tolist()),
                    )
                    db.add(row)
                else:
                    row.content_hash = hashes[cache_key]
                    row.dimensions = len(vector)
                    row.embedding_json = json.dumps(vector.tolist())

    query_vector = np.asarray(encoder.encode(
        [query], convert_to_numpy=True, normalize_embeddings=True,
        batch_size=1, show_progress_bar=False,
    )[0], dtype=np.float32)
    scores = {
        index: max(0.0, _cosine(
            query_vector,
            cached[resume.id if resume.id is not None else f"transient:{index}"],
        ))
        for index, resume in enumerate(resumes)
    }
    order = sorted(scores, key=lambda index: (-scores[index], index))
    record_latency(model_name, (time.perf_counter() - started) * 1000)
    return scores, order


def _bm25_retrieve(query: str, texts):
    started = time.perf_counter()
    tokenized = [_tokens(text) or [""] for text in texts]
    model = BM25Okapi(tokenized)
    values = np.asarray(model.get_scores(_tokens(query)), dtype=float)
    order = sorted(range(len(texts)), key=lambda index: (-values[index], index))
    record_latency("rank-bm25", (time.perf_counter() - started) * 1000)
    return values, order


def _rerank(query: str, texts, candidate_indices: list[int], reranker=None, info=None):
    reranker, model_name = _resolve_reranker(reranker)
    if info is not None:
        info["model"] = model_name
    started = time.perf_counter()
    pairs = [[query, texts[index]] for index in candidate_indices]
    values = np.asarray(
        reranker.predict(pairs, batch_size=16, show_progress_bar=False),
        dtype=float,
    ).reshape(-1)
    if len(values) != len(candidate_indices):
        raise RuntimeError("Cross-encoder returned an unexpected number of scores.")
    probabilities = 1.0 / (1.0 + np.exp(-np.clip(values, -40, 40)))
    record_latency(model_name, (time.perf_counter() - started) * 1000)
    return {index: float(score) for index, score in zip(candidate_indices, probabilities)}


def _variants(term: str) -> list[str]:
    """The skill itself plus any known surface forms (skill normalisation)."""
    key = term.lower()
    forms = [key]
    for canon, aliases in SKILL_ALIASES.items():
        if key == canon or key in aliases:
            forms.extend([canon, *aliases])
    return list(dict.fromkeys(forms))


def _find_term(text: str, term: str):
    for form in _variants(term):
        match = re.search(
            r"(?<![a-z0-9+#])" + re.escape(form) + r"(?![a-z0-9+#])",
            text,
            flags=re.IGNORECASE,
        )
        if match is not None:
            return match
    return None


def _contains_term(text: str, term: str) -> bool:
    return _find_term(text, term) is not None


def _source_for(text: str, sections: list) -> dict:
    normalized = text.casefold()
    for section in sections:
        if normalized and normalized in (section.content or "").casefold():
            return {
                "section_id": section.id,
                "section_type": section.section_type,
                "page_number": section.page_number,
                "source_method": section.source_method,
            }
    return {}


def _evidence(text: str, terms: list[str], kind: str, sections: list) -> list[dict]:
    evidence = []
    for term in terms:
        match = _find_term(text, term)
        if match is None:
            continue
        start = max(0, text.rfind("\n", 0, match.start()) + 1)
        end = text.find("\n", match.end())
        if end < 0:
            end = len(text)
        quote = text[start:end].strip()
        evidence.append({
            "type": kind,
            "term": term,
            "matched_as": match.group(0),
            "quote": quote,
            "source": _source_for(quote, sections),
        })
    return evidence


def _semantic_context(query: str, text: str, sections: list) -> dict | None:
    """Return the most BM25-relevant literal resume line as context evidence."""
    lines = [line.strip() for line in text.splitlines() if len(line.strip()) >= 12]
    if not lines:
        return None
    query_tokens = _tokens(query)
    corpus = [_tokens(line) or [""] for line in lines]
    scores = np.asarray(BM25Okapi(corpus).get_scores(query_tokens), dtype=float)
    best = int(np.argmax(scores))
    if not query_tokens or scores[best] <= 0:
        return None
    return {
        "type": "semantic_context",
        "quote": lines[best],
        "source": _source_for(lines[best], sections),
        "retrieval_score": round(float(scores[best]), 6),
    }


def _experience(text: str, minimum: float | None, maximum: float | None):
    if minimum is None and maximum is None:
        return None, None
    matches = list(re.finditer(
        r"(\d+(?:\.\d+)?)\s*\+?\s*years?\b", text, re.IGNORECASE
    ))
    if not matches:
        return 0.0, None
    # Use the largest explicit numeric claim; no years are inferred from dates.
    match = max(matches, key=lambda item: float(item.group(1)))
    claimed = float(match.group(1))
    if minimum is not None and claimed < minimum:
        score = claimed / minimum if minimum else 1.0
    elif maximum is not None and claimed > maximum:
        score = maximum / claimed if claimed else 1.0
    else:
        score = 1.0
    start = max(0, text.rfind("\n", 0, match.start()) + 1)
    end = text.find("\n", match.end())
    if end < 0:
        end = len(text)
    return min(1.0, score), {
        "type": "experience",
        "term": match.group(0),
        "quote": text[start:end].strip(),
    }


def retrieve_candidates(
    job, resumes, *, db=None, retrieval_mode="hybrid", rerank=True,
    rerank_top_k=20, dense_encoder=None, cross_encoder=None,
) -> list[dict]:
    """Run lexical/dense retrieval, RRF and optional top-k reranking."""
    if retrieval_mode not in {"hybrid", "bm25"}:
        raise ValueError("retrieval_mode must be 'hybrid' or 'bm25'.")
    if not resumes:
        return []
    required = json.loads(job.required_skills or "[]")
    preferred = json.loads(job.preferred_skills or "[]")
    query = _feature_text(" ".join([job.title, job.description, *required, *preferred]))
    feature_texts = [ranking_text(resume) for resume in resumes]
    _, bm25_order = _bm25_retrieve(query, feature_texts)
    orders = [bm25_order]
    semantic_scores = {index: None for index in range(len(resumes))}
    dense_info: dict = {}
    rerank_info: dict = {}
    if retrieval_mode == "hybrid":
        semantic_scores, dense_order = _dense_retrieve(
            query, resumes, feature_texts, db, dense_encoder, dense_info
        )
        orders.append(dense_order)
    fused = reciprocal_rank_fusion(orders, k=RRF_K)
    fused_scores = dict(fused)
    candidate_order = [index for index, _ in fused]
    cross_scores = {}
    if rerank:
        cross_scores = _rerank(
            query, feature_texts, candidate_order[:max(1, rerank_top_k)], cross_encoder,
            rerank_info,
        )
    dense_name = dense_info.get("model")
    rerank_name = rerank_info.get("model")
    if retrieval_mode == "bm25":
        retrieval_method = "bm25_rrf"
    elif dense_name == LOCAL_EMBEDDING_ID:
        retrieval_method = "bm25_localhash_rrf"
    else:
        retrieval_method = "bm25_minilm_rrf"
    return [
        {
            "resume": resume,
            "feature_text": feature_texts[index],
            "retrieval_rank": rank,
            "semantic_score": cross_scores.get(index, semantic_scores[index]),
            "rrf_score": fused_scores[index],
            "retrieval_method": retrieval_method,
            "embedding_model": dense_name,
            "rrf_k": RRF_K,
            "reranker": rerank_name if index in cross_scores else None,
            "pipeline_version": RANKING_PIPELINE_VERSION,
            "model_versions": {
                "bm25": "rank-bm25",
                "dense_embedding": dense_name,
                "cross_encoder": rerank_name if index in cross_scores else None,
                "rrf": f"reciprocal-rank-fusion-k{RRF_K}",
                "rubric": "ats-rubric-scorer",
                "skill_normaliser": "ats-skill-normaliser",
            },
        }
        for rank, index in enumerate(candidate_order, start=1)
        for resume in (resumes[index],)
    ]


def score_candidates(job, candidates, weights=None, sections_by_resume=None) -> list[dict]:
    """Score retrieved candidates against explicit job criteria and cite text."""
    configured = {**DEFAULT_WEIGHTS, **(weights or {})}
    if set(configured) != set(DEFAULT_WEIGHTS):
        raise ValueError("Weights may contain only the five documented criteria.")
    if any(not math.isfinite(value) or value < 0 for value in configured.values()):
        raise ValueError("Ranking weights must be finite and nonnegative.")
    if sum(configured.values()) <= 0:
        raise ValueError("At least one ranking weight must be greater than zero.")
    required = [str(value).lower() for value in json.loads(job.required_skills or "[]")]
    preferred = [str(value).lower() for value in json.loads(job.preferred_skills or "[]")]
    education = [str(value).lower() for value in json.loads(job.education_requirements or "[]")]
    sections_by_resume = sections_by_resume or {}
    query = _feature_text(" ".join([job.title, job.description, *required, *preferred]))
    results = []
    for candidate in candidates:
        resume = candidate["resume"]
        source_text = resume.extracted_text or ""
        text = candidate["feature_text"]
        normalized = text.lower()
        required_hits = [term for term in required if _contains_term(normalized, term)]
        missing_required = [term for term in required if term not in required_hits]
        preferred_hits = [term for term in preferred if _contains_term(normalized, term)]
        education_hits = [term for term in education if term in normalized]
        experience_score, experience_evidence = _experience(
            text, job.min_experience_years, job.max_experience_years
        )
        components = {
            "required_skills": len(required_hits) / len(required) if required else None,
            "semantic_relevance": candidate["semantic_score"],
            "experience_relevance": experience_score,
            "education": len(education_hits) / len(education) if education else None,
            "preferred_skills": len(preferred_hits) / len(preferred) if preferred else None,
        }
        active = [key for key, value in components.items() if value is not None]
        total_weight = sum(configured[key] for key in active)
        score = sum(components[key] * configured[key] for key in active) / total_weight if total_weight else 0.0
        sections = sections_by_resume.get(resume.id, [])
        evidence = (
            _evidence(source_text, required_hits, "required_skill", sections)
            + _evidence(source_text, preferred_hits, "preferred_skill", sections)
            + _evidence(source_text, education_hits, "education", sections)
        )
        context = _semantic_context(query, text, sections)
        if context:
            evidence.append(context)
        if experience_evidence:
            experience_evidence["source"] = _source_for(experience_evidence["quote"], sections)
            evidence.append(experience_evidence)
        evidence.append({
            "type": "retrieval",
            "method": candidate["retrieval_method"],
            "rrf_score": candidate["rrf_score"],
        })
        results.append({
            "resume": resume,
            "score": round(float(score), 6),
            "breakdown": {
                key: round(float(value), 6) if value is not None else None
                for key, value in components.items()
            },
            "weights": configured,
            "matched_required_skills": required_hits,
            "missing_required_skills": missing_required,
            "pipeline_version": candidate["pipeline_version"],
            "model_versions": candidate["model_versions"],
            "retrieval_rank": candidate["retrieval_rank"],
            "rrf_score": candidate["rrf_score"],
            "evidence": evidence,
            "retrieval_method": candidate["retrieval_method"],
            "reranker": candidate["reranker"],
            "explanation": (
                "Criteria scores use explicit job requirements and filtered resume text. "
                "Evidence quotes link to original parsed sections where available. "
                "Human review is required; the score is not a hiring decision."
            ),
        })
    results.sort(key=lambda item: (
        -item["score"], -item["rrf_score"], item["resume"].id or 0
    ))
    return results


def rank_candidates(
    job, resumes, weights: dict | None = None, *, db=None,
    sections_by_resume: dict[int, list] | None = None,
    retrieval_mode: str = "hybrid", rerank: bool = True,
    rerank_top_k: int = 20, dense_encoder=None, cross_encoder=None,
) -> list[dict]:
    """Compatibility wrapper around separate retrieval and ranking stages."""
    candidates = retrieve_candidates(
        job, resumes, db=db, retrieval_mode=retrieval_mode, rerank=rerank,
        rerank_top_k=rerank_top_k, dense_encoder=dense_encoder,
        cross_encoder=cross_encoder,
    )
    return score_candidates(job, candidates, weights, sections_by_resume)
