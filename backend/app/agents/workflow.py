"""Bounded deterministic ranking workflow with persisted stage traces.

These six agents are explicit software components, not autonomous LLM agents.
They call deterministic extraction/retrieval/scoring code and optional local
embedding models. No agent calls an LLM or makes a hiring decision.
"""

import json
import math
import time
from dataclasses import dataclass
from enum import Enum

from backend.app.database.models import AgentTrace
from backend.app.services.ranking import (
    DEFAULT_WEIGHTS,
    retrieve_candidates,
    score_candidates,
)


class WorkflowState(str, Enum):
    PLANNED = "planned"
    JD_EXTRACTED = "jd_extracted"
    RETRIEVED = "retrieved"
    RANKED = "ranked"
    CRITIQUED = "critiqued"
    COMPLIANCE_CHECKED = "compliance_checked"
    COMPLETE = "complete"
    FAILED = "failed"


STATE_SEQUENCE = (
    WorkflowState.PLANNED,
    WorkflowState.JD_EXTRACTED,
    WorkflowState.RETRIEVED,
    WorkflowState.RANKED,
    WorkflowState.CRITIQUED,
    WorkflowState.COMPLIANCE_CHECKED,
    WorkflowState.COMPLETE,
)
MAX_AGENT_ITERATIONS = 6
MAX_CRITIC_ITERATIONS = 1
ALLOWED_RANKING_FEATURES = frozenset(DEFAULT_WEIGHTS)


class WorkflowError(RuntimeError):
    pass


@dataclass
class WorkflowContext:
    job: object
    resumes: list
    db: object
    ranking_run_id: int
    sections_by_resume: dict
    weights: dict
    retrieval_mode: str
    rerank: bool
    rerank_top_k: int


class PlannerAgent:
    name = "Planner Agent"
    state = WorkflowState.PLANNED

    def execute(self, context, _data):
        if context.retrieval_mode not in {"hybrid", "bm25"}:
            raise ValueError("Unknown retrieval mode.")
        if len(STATE_SEQUENCE) - 1 > MAX_AGENT_ITERATIONS:
            raise WorkflowError("Workflow exceeds the configured iteration limit.")
        score_candidates(context.job, [], context.weights)
        return {"plan": [state.value for state in STATE_SEQUENCE[:-1]], "max_iterations": MAX_AGENT_ITERATIONS}


class JDExtractorAgent:
    name = "JD Extractor Agent"
    state = WorkflowState.JD_EXTRACTED

    def execute(self, context, _data):
        # Use the already persisted recruiter-overridable structured JD fields.
        # This step does not invent or re-interpret requirements.
        return {
            "job_id": context.job.id,
            "required_skills": json.loads(context.job.required_skills or "[]"),
            "preferred_skills": json.loads(context.job.preferred_skills or "[]"),
            "education_requirements": json.loads(context.job.education_requirements or "[]"),
            "min_experience_years": context.job.min_experience_years,
            "max_experience_years": context.job.max_experience_years,
        }


class RetrieverAgent:
    name = "Retriever Agent"
    state = WorkflowState.RETRIEVED

    def execute(self, context, data):
        return retrieve_candidates(
            context.job,
            context.resumes,
            db=context.db,
            retrieval_mode=context.retrieval_mode,
            rerank=context.rerank,
            rerank_top_k=context.rerank_top_k,
        )


class RankingAgent:
    name = "Ranking Agent"
    state = WorkflowState.RANKED

    def execute(self, context, candidates):
        return score_candidates(
            context.job,
            candidates,
            context.weights,
            context.sections_by_resume,
        )


class CriticAgent:
    name = "Critic Agent"
    state = WorkflowState.CRITIQUED

    def execute(self, context, results):
        issues = []
        for item in results:
            if not math.isfinite(item["score"]) or not 0 <= item["score"] <= 1:
                issues.append(f"resume {item['resume'].id}: score out of range")
            source = item["resume"].extracted_text or ""
            for evidence in item["evidence"]:
                if evidence["type"] in {"required_skill", "preferred_skill", "education"}:
                    if evidence["quote"] not in source:
                        issues.append(f"resume {item['resume'].id}: evidence is not literal source text")
        if issues:
            raise WorkflowError("Critic rejected candidate results: " + "; ".join(issues))
        return {
            "results": results,
            "critique": {"checked_candidates": len(results), "issues": issues, "iterations": 1},
        }


class ComplianceAgent:
    name = "Compliance Agent"
    state = WorkflowState.COMPLIANCE_CHECKED

    def execute(self, _context, critic_output):
        results = critic_output["results"]
        unexpected = {
            key
            for item in results
            for key in item["breakdown"]
            if key not in ALLOWED_RANKING_FEATURES
        }
        if unexpected:
            raise WorkflowError("Unapproved ranking features were detected.")
        return {
            "results": results,
            "compliance": {
                "ranking_features": sorted(ALLOWED_RANKING_FEATURES),
                "human_review_required": True,
                "automated_hiring_decision": False,
            },
        }


AGENTS = (
    PlannerAgent(),
    JDExtractorAgent(),
    RetrieverAgent(),
    RankingAgent(),
    CriticAgent(),
    ComplianceAgent(),
)


def _trace_summary(value):
    if isinstance(value, list):
        summary = {"count": len(value)}
        if value and isinstance(value[0], dict):
            for key in ("retrieval_method", "reranker", "model_versions", "pipeline_version"):
                if key in value[0]:
                    summary[key] = value[0][key]
            if "breakdown" in value[0] and value[0]["breakdown"]:
                summary["score_dimensions"] = sorted(value[0]["breakdown"])
        return summary
    if isinstance(value, dict):
        return {
            key: ({"count": len(item)} if isinstance(item, list) else item)
            for key, item in value.items()
            if key != "results"
        } | ({"result_count": len(value["results"])} if "results" in value else {})
    return {"type": type(value).__name__}


def execute_ranking_workflow(context: WorkflowContext) -> list[dict]:
    """Execute every state once, checkpointing inputs/outcomes to AgentTrace."""
    data = None
    previous_state = None
    for iteration, agent in enumerate(AGENTS, start=1):
        if iteration > MAX_AGENT_ITERATIONS:
            raise WorkflowError("Agent iteration limit exceeded.")
        if previous_state and STATE_SEQUENCE[iteration - 1] != agent.state:
            raise WorkflowError("Invalid workflow state transition.")
        started = time.perf_counter()
        trace = AgentTrace(
            ranking_run_id=context.ranking_run_id,
            agent_name=agent.name,
            state=agent.state.value,
            input_summary=json.dumps(_trace_summary(data)),
            status="started",
        )
        context.db.add(trace)
        context.db.flush()
        try:
            data = agent.execute(context, data)
            trace.output_summary = json.dumps(_trace_summary(data))
            trace.status = "completed"
        except Exception as exc:
            trace.output_summary = json.dumps({"error": str(exc)[:500]})
            trace.status = "failed"
            trace.duration_ms = int((time.perf_counter() - started) * 1000)
            context.db.flush()
            raise
        trace.duration_ms = int((time.perf_counter() - started) * 1000)
        context.db.flush()
        previous_state = agent.state
    return data.get("results", []) if isinstance(data, dict) else []
