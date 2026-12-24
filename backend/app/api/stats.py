from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.database.database import get_db
from backend.app.database.models import Job, RankingResult, RankingRun, Resume
from backend.app.security import get_current_user
from backend.app.services.model_registry import registry_entries

router = APIRouter(prefix="/api/v1/stats", tags=["Overview"])


@router.get("")
def overview(db: Session = Depends(get_db), _user=Depends(get_current_user)):
    """Counts for the recruiter overview screen."""
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    decisions = dict(db.execute(
        select(RankingResult.human_decision, func.count()).group_by(RankingResult.human_decision)
    ).all())
    latest = db.scalars(select(RankingRun).order_by(RankingRun.id.desc()).limit(5)).all()
    jobs = {j.id: j.title for j in db.scalars(select(Job)).all()}
    return {
        "jobs": count(Job),
        "resumes": count(Resume),
        "resumes_parsed": count(Resume, Resume.parsing_status == "completed"),
        "runs": count(RankingRun),
        "decisions": decisions,
        "models": len(registry_entries()),
        "recent_runs": [
            {"run_id": r.id, "job_id": r.job_id, "job_title": jobs.get(r.job_id, "Deleted job"),
             "status": r.status, "started_at": r.started_at}
            for r in latest
        ],
    }
