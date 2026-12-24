"""Privacy-safe candidate deletion with dependency and source-file cleanup."""

import json
import uuid
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.app.database.database import PROJECT_ROOT
from backend.app.database.models import (
    Approval,
    AuditLog,
    RankingResult,
    Resume,
    ResumeEmbedding,
    ResumeSection,
)
from backend.app.ingestion.service import RESUME_DIR


def _stored_resume_path(relative_path: str) -> Path:
    root = RESUME_DIR.resolve()
    path = (PROJECT_ROOT / relative_path).resolve()
    if not path.is_relative_to(root):
        raise HTTPException(
            status_code=409,
            detail="Stored resume path is outside the managed resume directory; deletion was stopped.",
        )
    return path


def delete_candidate(db: Session, resume_id: int, actor_id: int) -> dict:
    resume = db.get(Resume, resume_id)
    if resume is None:
        raise HTTPException(status_code=404, detail="Resume not found.")
    source_path = _stored_resume_path(resume.file_path)
    staged_path = None
    if source_path.exists():
        staged_path = source_path.with_name(
            source_path.name + f".deleting-{uuid.uuid4().hex}"
        )
        try:
            source_path.replace(staged_path)
        except OSError as exc:
            raise HTTPException(
                status_code=500,
                detail="Resume source file could not be staged; no candidate records were deleted.",
            ) from exc

    result_ids = select(RankingResult.id).where(RankingResult.resume_id == resume_id)
    audit = AuditLog(
        actor_id=actor_id,
        action="candidate_deleted",
        entity_type="resume",
        entity_id=str(resume_id),
        details=json.dumps({"source_file_status": "pending_cleanup"}),
    )
    try:
        db.execute(delete(Approval).where(Approval.ranking_result_id.in_(result_ids)))
        db.execute(delete(RankingResult).where(RankingResult.resume_id == resume_id))
        db.execute(delete(ResumeEmbedding).where(ResumeEmbedding.resume_id == resume_id))
        db.execute(delete(ResumeSection).where(ResumeSection.resume_id == resume_id))
        db.delete(resume)
        db.add(audit)
        db.commit()
    except Exception:
        db.rollback()
        if staged_path is not None and staged_path.exists():
            staged_path.replace(source_path)
        raise

    if staged_path is None:
        file_status = "already_missing"
    else:
        try:
            staged_path.unlink()
            file_status = "deleted"
        except OSError:
            file_status = "cleanup_failed"

    audit.details = json.dumps({"source_file_status": file_status})
    db.commit()
    return {
        "resume_id": resume_id,
        "deleted": True,
        "source_file_status": file_status,
        "ranking_results_deleted": True,
        "audit_log_id": audit.id,
    }
