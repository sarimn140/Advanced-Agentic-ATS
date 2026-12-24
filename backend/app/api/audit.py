import json
import os

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.database.database import get_db
from backend.app.database.models import AuditLog, Resume
from backend.app.security import require_admin


router = APIRouter(tags=["Audit and Privacy"])


@router.get("/api/v1/audit")
def list_audit_events(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _admin=Depends(require_admin),
):
    events = db.scalars(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    ).all()
    return [
        {
            "id": event.id,
            "actor_id": event.actor_id,
            "action": event.action,
            "entity_type": event.entity_type,
            "entity_id": event.entity_id,
            "details": json.loads(event.details) if event.details else {},
            "created_at": event.created_at,
        }
        for event in events
    ]


@router.get("/api/v1/privacy/retention")
def retention_status(
    db: Session = Depends(get_db),
    _admin=Depends(require_admin),
):
    raw_days = os.environ.get("ATS_RESUME_RETENTION_DAYS")
    if raw_days is None:
        return {"configured": False, "retention_days": None, "expired_candidates": None}
    try:
        days = int(raw_days)
    except ValueError as exc:
        raise HTTPException(
            status_code=503,
            detail="ATS_RESUME_RETENTION_DAYS must be a positive integer.",
        ) from exc
    if days < 1:
        raise HTTPException(
            status_code=503,
            detail="ATS_RESUME_RETENTION_DAYS must be a positive integer.",
        )
    cutoff = func.datetime("now", f"-{days} days")
    expired = db.scalar(
        select(func.count()).select_from(Resume).where(Resume.created_at < cutoff)
    ) or 0
    return {
        "configured": True,
        "retention_days": days,
        "expired_candidates": expired,
        "automatic_deletion": False,
        "policy": "Review the expired count and use authorized candidate deletion; no automatic purge runs.",
    }
