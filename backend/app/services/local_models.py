"""Offline fallback models so the full pipeline runs with zero downloads.

These are deliberately simple, deterministic and fully inspectable. They are
NOT neural networks and the registry says so. They exist so that

* the seeded demo runs offline (brief section 2: "a seeded dataset that runs
  offline"),
* the hybrid and rerank stages can always be exercised and ablated, and
* every ranking item can cite the exact model ids that produced it.

When the pretrained sentence-transformers weights are cached locally, the
resolver in ``ranking.py`` prefers them and records their ids instead.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter

import numpy as np

LOCAL_EMBEDDING_ID = "ats-hash-embed"
LOCAL_RERANKER_ID = "ats-feature-reranker"

_WORD = re.compile(r"[a-z0-9+#.]+")

# Skill / phrase normalisation. Each canonical form maps to the surface forms a
# resume may use. Used for retrieval (dense encoder) and for skill matching.
SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "javascript": ("js", "ecmascript", "es6"),
    "typescript": ("ts",),
    "kubernetes": ("k8s",),
    "postgresql": ("postgres", "psql"),
    "machine learning": ("ml",),
    "natural language processing": ("nlp",),
    "continuous integration": ("ci/cd", "ci cd", "cicd"),
    "amazon web services": ("aws",),
    "google cloud platform": ("gcp",),
    "rest api": ("restful api", "rest apis", "restful apis"),
    "sql": ("structured query language",),
    "scikit-learn": ("sklearn",),
    "tensorflow": ("tf",),
    "node.js": ("nodejs", "node js"),
    "react": ("reactjs", "react.js"),
    "docker": ("containerization", "containers"),
    "python": ("py",),
}
_SURFACE_TO_CANON = {
    alias: canon for canon, aliases in SKILL_ALIASES.items() for alias in aliases
}

# Light concept groups: words that mean nearly the same thing for hiring text.
# This is what lets the hash encoder retrieve paraphrases that BM25 misses.
_CONCEPTS: dict[str, tuple[str, ...]] = {
    "c_build": ("build", "built", "develop", "developed", "developing", "engineer",
                "engineered", "implement", "implemented", "created", "designed", "design"),
    "c_service": ("api", "apis", "service", "services", "microservice", "microservices",
                  "backend", "endpoint", "endpoints"),
    "c_data": ("data", "dataset", "datasets", "analytics", "etl", "pipeline", "pipelines",
               "warehouse"),
    "c_model": ("model", "models", "ml", "ai", "learning", "neural", "classifier",
                "prediction", "predictive"),
    "c_cloud": ("cloud", "aws", "azure", "gcp", "deployment", "deployed", "infrastructure"),
    "c_lead": ("lead", "led", "managed", "mentored", "mentor", "owned", "ownership"),
    "c_test": ("test", "tests", "testing", "pytest", "qa", "quality", "automation"),
    "c_web": ("web", "frontend", "ui", "react", "javascript", "typescript", "html", "css"),
    "c_db": ("database", "databases", "sql", "postgresql", "mysql", "sqlite", "nosql"),
    "c_sec": ("security", "authentication", "oauth", "jwt", "encryption", "privacy"),
}
_WORD_TO_CONCEPT = {w: c for c, words in _CONCEPTS.items() for w in words}

_DIM = 768


def canonicalise(text: str) -> str:
    """Lower-case and rewrite known aliases to their canonical skill name."""
    lowered = (text or "").lower()
    for alias, canon in sorted(_SURFACE_TO_CANON.items(), key=lambda p: -len(p[0])):
        lowered = re.sub(
            r"(?<![a-z0-9+#])" + re.escape(alias) + r"(?![a-z0-9+#])", canon, lowered
        )
    return lowered


def _tokens(text: str) -> list[str]:
    return [t.strip(".") for t in _WORD.findall(canonicalise(text)) if t.strip(".")]


def _slot(feature: str) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    value = int.from_bytes(digest, "little")
    return value % _DIM, 1.0 if (value >> 40) & 1 else -1.0


class LocalHashEncoder:
    """Signed feature-hashing text encoder (unigrams, bigrams, concepts)."""

    model_id = LOCAL_EMBEDDING_ID
    dimensions = _DIM

    def _vector(self, text: str) -> np.ndarray:
        tokens = _tokens(text)
        counts: Counter[str] = Counter()
        for token in tokens:
            counts[f"u:{token}"] += 1.0
            concept = _WORD_TO_CONCEPT.get(token)
            if concept:
                counts[f"k:{concept}"] += 0.8
        for left, right in zip(tokens, tokens[1:]):
            counts[f"b:{left}_{right}"] += 0.6
        vector = np.zeros(_DIM, dtype=np.float32)
        for feature, count in counts.items():
            slot, sign = _slot(feature)
            vector[slot] += sign * (1.0 + math.log(count))
        norm = float(np.linalg.norm(vector))
        return vector / norm if norm else vector

    def encode(self, texts, **_kwargs):
        if isinstance(texts, str):
            texts = [texts]
        return np.vstack([self._vector(text) for text in texts]) if len(texts) else np.zeros((0, _DIM))


class LocalFeatureReranker:
    """Pairwise reranker: reads query and resume together, like a cross-encoder.

    Scores combine IDF-weighted query coverage, bigram overlap and a proximity
    bonus for query terms that occur close together. Returns logits (the caller
    applies a sigmoid), so it is a drop-in for ``CrossEncoder.predict``.
    """

    model_id = LOCAL_RERANKER_ID

    def predict(self, pairs, **_kwargs):
        pairs = list(pairs)
        if not pairs:
            return np.zeros(0)
        docs = [set(_tokens(doc)) for _q, doc in pairs]
        df: Counter[str] = Counter()
        for doc in docs:
            df.update(doc)
        n = len(docs)
        out = []
        for (query, doc_text), doc_set in zip(pairs, docs):
            q_tokens = list(dict.fromkeys(_tokens(query)))
            d_tokens = _tokens(doc_text)
            if not q_tokens or not d_tokens:
                out.append(-4.0)
                continue
            idf = {t: math.log(1 + (n + 1) / (1 + df[t])) for t in q_tokens}
            total = sum(idf.values()) or 1.0
            coverage = sum(idf[t] for t in q_tokens if t in doc_set) / total
            q_bi = set(zip(q_tokens, q_tokens[1:]))
            d_bi = set(zip(d_tokens, d_tokens[1:]))
            bigram = len(q_bi & d_bi) / len(q_bi) if q_bi else 0.0
            positions = [i for i, t in enumerate(d_tokens) if t in idf]
            window = 0.0
            if positions:
                dense = 0
                for left in range(len(positions)):
                    right = left
                    while right + 1 < len(positions) and positions[right + 1] - positions[left] <= 24:
                        right += 1
                    dense = max(dense, right - left + 1)
                window = min(dense / max(4, len(q_tokens) * 0.5), 1.0)
            out.append((coverage * 5.0 + bigram * 3.0 + window * 2.0) - 4.0)
        return np.asarray(out, dtype=float)
