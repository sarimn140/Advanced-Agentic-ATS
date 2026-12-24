import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database.database import get_db
from backend.app.database.models import AuditLog, Job
from backend.app.schemas.jobs import JobCreate, JobRequirementsUpdate, JobResponse
from backend.app.services.jd_extractor import extract_job_description
from backend.app.security import get_current_user


router = APIRouter(
    prefix="/api/v1/jobs",
    tags=["Jobs"],
)


def serialize_job(job: Job) -> dict:
    return {
        "id": job.id,
        "title": job.title,
        "description": job.description,
        "required_skills": json.loads(job.required_skills),
        "preferred_skills": json.loads(job.preferred_skills),
        "min_experience_years": job.min_experience_years,
        "max_experience_years": job.max_experience_years,
        "education_requirements": json.loads(
            job.education_requirements
        ),
        "responsibilities": json.loads(job.responsibilities),
        "extraction_metadata": json.loads(job.extraction_metadata),
        "status": job.status,
        "created_at": job.created_at,
    }


@router.post("", response_model=JobResponse, status_code=201)
def create_job(
    payload: JobCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    try:
        extracted = extract_job_description(payload.description)

        # Explicit recruiter-provided fields take priority.
        title = payload.title or extracted["title"]

        required_skills = (
            payload.required_skills
            if payload.required_skills is not None
            else extracted["required_skills"]
        )

        preferred_skills = (
            payload.preferred_skills
            if payload.preferred_skills is not None
            else extracted["preferred_skills"]
        )

        min_experience = (
            payload.min_experience_years
            if payload.min_experience_years is not None
            else extracted["min_experience_years"]
        )

        max_experience = (
            payload.max_experience_years
            if payload.max_experience_years is not None
            else extracted["max_experience_years"]
        )

        education = (
            payload.education_requirements
            if payload.education_requirements is not None
            else extracted["education_requirements"]
        )

        responsibilities = (
            payload.responsibilities
            if payload.responsibilities is not None
            else extracted["responsibilities"]
        )

        job = Job(
            title=title,
            description=payload.description,
            required_skills=json.dumps(required_skills),
            preferred_skills=json.dumps(preferred_skills),
            min_experience_years=min_experience,
            max_experience_years=max_experience,
            education_requirements=json.dumps(education),
            responsibilities=json.dumps(responsibilities),
            extraction_metadata=json.dumps({
                "method": extracted["extraction_method"],
                "status": "heuristic",
                "manual_overrides": [
                    field
                    for field in [
                        "title",
                        "required_skills",
                        "preferred_skills",
                        "min_experience_years",
                        "max_experience_years",
                        "education_requirements",
                        "responsibilities",
                    ]
                    if getattr(payload, field) is not None
                ],
            }),
            status="draft",
            created_by=user.id,
        )

        db.add(job)
        db.commit()
        db.refresh(job)

        return serialize_job(job)

    except Exception:
        db.rollback()
        raise


@router.get("", response_model=list[JobResponse])
def list_jobs(db: Session = Depends(get_db), _user=Depends(get_current_user)):
    jobs = db.scalars(
        select(Job).order_by(Job.created_at.desc())
    ).all()

    return [serialize_job(job) for job in jobs]


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: int,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
):
    job = db.get(Job, job_id)

    if job is None:
        raise HTTPException(
            status_code=404,
            detail="Job not found.",
        )

    return serialize_job(job)


@router.patch("/{job_id}/requirements", response_model=JobResponse)
def update_job_requirements(
    job_id: int,
    payload: JobRequirementsUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Save recruiter-confirmed requirements for jobs created from short JDs."""
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")

    previous_skills = json.loads(job.required_skills or "[]")
    job.required_skills = json.dumps(payload.required_skills)
    metadata = json.loads(job.extraction_metadata or "{}")
    overrides = set(metadata.get("manual_overrides", []))
    overrides.add("required_skills")
    metadata["manual_overrides"] = sorted(overrides)
    metadata["requirements_updated_at"] = datetime.now(timezone.utc).isoformat()
    metadata["requirements_updated_by"] = user.id
    job.extraction_metadata = json.dumps(metadata)
    db.add(AuditLog(
        actor_id=user.id,
        action="job_requirements_updated",
        entity_type="job",
        entity_id=str(job.id),
        details=json.dumps({
            "previous_required_skills": previous_skills,
            "required_skills": payload.required_skills,
        }),
    ))
    db.commit()
    db.refresh(job)
    return serialize_job(job)
