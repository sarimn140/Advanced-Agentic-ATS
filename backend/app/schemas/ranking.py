from typing import Literal

from pydantic import BaseModel, Field


class RankingRequest(BaseModel):
    weights: dict[str, float] | None = None
    retrieval_mode: Literal["hybrid", "bm25"] = "hybrid"
    rerank: bool = True
    rerank_top_k: int = Field(default=20, ge=1, le=100)


class HumanDecision(BaseModel):
    decision: Literal["approved", "rejected", "needs_review", "shortlisted", "offer"]
    comments: str | None = Field(default=None, max_length=2000)
