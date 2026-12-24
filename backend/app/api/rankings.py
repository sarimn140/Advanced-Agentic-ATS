import json
import time
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.agents.workflow import (
    WorkflowContext,
    WorkflowError,
    execute_ranking_workflow,
)
from backend.app.database.database import SessionLocal, get_db
from backend.app.database.models import (
    Approval,
    AuditLog,
    AgentTrace,
    Job,
    RankingResult,
    RankingRun,
    Resume,
    ResumeSection,
    User,
)
from backend.app.schemas.ranking import HumanDecision, RankingRequest
from backend.app.services.ranking import DEFAULT_WEIGHTS, ModelUnavailable
from backend.app.security import get_current_user


router = APIRouter(tags=["Rankings"])


def _fail(db: Session, run: RankingRun) -> None:
    run.status = "failed"
    run.completed_at = datetime.now(timezone.utc)
    db.commit()


def _execute_run(db: Session, run: RankingRun, job: Job, payload: RankingRequest, user_id: int) -> dict:
    """Run the agent workflow for an existing RankingRun row and persist results.

    Raises ModelUnavailable / ValueError / WorkflowError (after marking the run
    failed) so callers can map them to HTTP errors or log them.
    """
    started = time.perf_counter()
    resumes = db.scalars(select(Resume).where(Resume.parsing_status == "completed")).all()
    run.status = "running"
    db.flush()
    try:
        sections = db.scalars(
            select(ResumeSection).where(
                ResumeSection.resume_id.in_([resume.id for resume in resumes])
            )
        ).all() if resumes else []
        sections_by_resume: dict = {}
        for section in sections:
            sections_by_resume.setdefault(section.resume_id, []).append(section)
        ranked = execute_ranking_workflow(WorkflowContext(
            job=job, resumes=resumes, db=db, ranking_run_id=run.id,
            sections_by_resume=sections_by_resume, weights=payload.weights,
            retrieval_mode=payload.retrieval_mode, rerank=payload.rerank,
            rerank_top_k=payload.rerank_top_k,
        ))
    except (ModelUnavailable, ValueError, WorkflowError):
        _fail(db, run)
        raise
    except Exception:
        _fail(db, run)
        raise

    run.status = "completed"
    response_results = []
    for rank, item in enumerate(ranked, start=1):
        resume = item["resume"]
        for evidence in item["evidence"]:
            evidence["resume_id"] = resume.id
        result = RankingResult(
            ranking_run_id=run.id,
            resume_id=resume.id,
            rank=rank,
            total_score=item["score"],
            score_breakdown=json.dumps({
                "scores": item["breakdown"],
                "weights": item["weights"],
                "retrieval_method": item["retrieval_method"],
                "matched_required_skills": item["matched_required_skills"],
                "missing_required_skills": item["missing_required_skills"],
                "pipeline_version": item["pipeline_version"],
                "model_versions": item["model_versions"],
                "retrieval_rank": item["retrieval_rank"],
                "rrf_score": item["rrf_score"],
                "reranker": item["reranker"],
            }),
            explanation=item["explanation"],
            evidence=json.dumps(item["evidence"]),
            human_decision="pending",
        )
        db.add(result)
        db.flush()
        response_results.append({
            "result_id": result.id,
            "resume_id": resume.id,
            "candidate_name": resume.candidate_name,
            "rank": rank,
            "score": item["score"],
            "breakdown": item["breakdown"],
            "weights": item["weights"],
            "matched_required_skills": item["matched_required_skills"],
            "missing_required_skills": item["missing_required_skills"],
            "pipeline_version": item["pipeline_version"],
            "model_versions": item["model_versions"],
            "retrieval_rank": item["retrieval_rank"],
            "rrf_score": item["rrf_score"],
            "retrieval_method": item["retrieval_method"],
            "reranker": item["reranker"],
            "explanation": item["explanation"],
            "evidence": item["evidence"],
            "human_decision": "pending",
        })
    run.completed_at = datetime.now(timezone.utc)
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    db.add(AuditLog(
        action="ranking_created",
        entity_type="ranking_run",
        entity_id=str(run.id),
        actor_id=user_id,
        details=json.dumps({"job_id": job.id, "candidate_count": len(ranked), "elapsed_ms": elapsed_ms}),
    ))
    db.commit()
    return {
        "run_id": run.id,
        "job_id": job.id,
        "status": run.status,
        "elapsed_ms": elapsed_ms,
        "weights": {**DEFAULT_WEIGHTS, **(payload.weights or {})},
        "results": response_results,
    }


@router.post("/api/v1/jobs/{job_id}/rankings", status_code=201)
def create_ranking(
    job_id: int,
    payload: RankingRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Synchronous ranking: returns the finished shortlist (fine for small pools)."""
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    run = RankingRun(job_id=job.id, status="running")
    db.add(run)
    db.flush()
    try:
        return _execute_run(db, run, job, payload, user.id)
    except ModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ValueError, WorkflowError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Ranking workflow failed; inspect the run traces.",
        ) from exc


def _background_run(run_id: int, job_id: int, payload: dict, user_id: int) -> None:
    """Worker for the async contract; owns its own DB session."""
    db = SessionLocal()
    try:
        run = db.get(RankingRun, run_id)
        job = db.get(Job, job_id)
        if run is None or job is None:
            return
        try:
            _execute_run(db, run, job, RankingRequest(**payload), user_id)
        except Exception:  # the failed status and failed-stage trace are already persisted
            db.rollback()
            run = db.get(RankingRun, run_id)
            if run is not None and run.status != "failed":
                _fail(db, run)
    finally:
        db.close()


@router.post("/api/v1/jobs/{job_id}/rankings/async", status_code=202)
def create_ranking_async(
    job_id: int,
    payload: RankingRequest,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Async contract: returns 202 immediately; poll ``status_url`` until completed/failed."""
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    run = RankingRun(job_id=job.id, status="queued")
    db.add(run)
    db.commit()
    background.add_task(_background_run, run.id, job.id, payload.model_dump(), user.id)
    return {"run_id": run.id, "status": "queued", "status_url": f"/api/v1/rankings/{run.id}"}


@router.get("/api/v1/jobs/{job_id}/rankings")
def list_runs(job_id: int, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    runs = db.scalars(
        select(RankingRun).where(RankingRun.job_id == job_id).order_by(RankingRun.id.desc()).limit(50)
    ).all()
    return [
        {"run_id": r.id, "status": r.status, "started_at": r.started_at, "completed_at": r.completed_at}
        for r in runs
    ]


@router.get("/api/v1/rankings/{run_id}")
def get_ranking(run_id: int, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    run = db.get(RankingRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Ranking run not found.")
    rows = db.execute(
        select(RankingResult, Resume)
        .join(Resume, Resume.id == RankingResult.resume_id)
        .where(RankingResult.ranking_run_id == run_id)
        .order_by(RankingResult.rank)
    ).all()
    traces = db.scalars(
        select(AgentTrace)
        .where(AgentTrace.ranking_run_id == run_id)
        .order_by(AgentTrace.id)
    ).all()
    results = []
    for result, resume in rows:
        breakdown = json.loads(result.score_breakdown)
        results.append({
            "result_id": result.id,
            "resume_id": resume.id,
            "candidate_name": resume.candidate_name,
            "rank": result.rank,
            "score": result.total_score,
            "breakdown": breakdown,
            "matched_required_skills": breakdown.get("matched_required_skills", []),
            "missing_required_skills": breakdown.get("missing_required_skills", []),
            "pipeline_version": breakdown.get("pipeline_version"),
            "model_versions": breakdown.get("model_versions", {}),
            "retrieval_rank": breakdown.get("retrieval_rank"),
            "rrf_score": breakdown.get("rrf_score"),
            "evidence": json.loads(result.evidence),
            "explanation": result.explanation,
            "human_decision": result.human_decision,
        })
    return {
        "run_id": run.id,
        "job_id": run.job_id,
        "status": run.status,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
        "traces": [
            {
                "agent": trace.agent_name,
                "state": trace.state,
                "status": trace.status,
                "input_summary": json.loads(trace.input_summary or "{}"),
                "output_summary": json.loads(trace.output_summary or "{}"),
                "duration_ms": trace.duration_ms,
            }
            for trace in traces
        ],
        "results": results,
    }


ADVERSE_OR_FINAL = {"rejected", "offer"}


@router.post("/api/v1/ranking-results/{result_id}/decision")
def record_human_decision(
    result_id: int,
    payload: HumanDecision,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Record a person's decision. Nothing adverse ever happens automatically.

    * ``rejected`` and ``offer`` need a written rationale (10+ characters).
    * ``offer`` additionally needs an administrator (hiring-manager sign-off).
    """
    result = db.get(RankingResult, result_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Ranking result not found.")
    if payload.decision in ADVERSE_OR_FINAL and len((payload.comments or "").strip()) < 10:
        raise HTTPException(
            status_code=422,
            detail="A written rationale of at least 10 characters is required to reject or make an offer.",
        )
    if payload.decision == "offer" and getattr(user, "role", "") != "admin":
        raise HTTPException(status_code=403, detail="Only an administrator can sign off an offer.")
    result.human_decision = payload.decision
    db.add(Approval(
        ranking_result_id=result.id,
        reviewer_id=user.id,
        decision=payload.decision,
        comments=payload.comments,
    ))
    db.add(AuditLog(
        action="human_decision_recorded",
        entity_type="ranking_result",
        entity_id=str(result.id),
        actor_id=user.id,
        details=json.dumps({"decision": payload.decision, "comments": payload.comments}),
    ))
    db.commit()
    return {"result_id": result.id, "human_decision": result.human_decision}


@router.get("/api/v1/ranking-results/{result_id}/approvals")
def decision_history(result_id: int, db: Session = Depends(get_db), _user=Depends(get_current_user)):
    rows = db.execute(
        select(Approval, User)
        .join(User, User.id == Approval.reviewer_id, isouter=True)
        .where(Approval.ranking_result_id == result_id)
        .order_by(Approval.id.desc())
    ).all()
    return [
        {"decision": a.decision, "comments": a.comments, "created_at": a.created_at,
         "reviewer": (u.full_name if u else None)}
        for a, u in rows
    ]
