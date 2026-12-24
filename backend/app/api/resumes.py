
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database.database import get_db
from backend.app.database.models import Resume, ResumeSection
from backend.app.ingestion.service import save_resume
from backend.app.security import get_current_user, require_admin


router = APIRouter(
    prefix="/api/v1/resumes",
    tags=["Resumes"],
)

MAX_FILE_SIZE = 10 * 1024 * 1024


@router.get("")
def list_resumes(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
):
    """List candidate intake metadata without returning contact details or resume text."""
    resumes = db.scalars(
        select(Resume)
        .order_by(Resume.created_at.desc(), Resume.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return [
        {
            "id": resume.id,
            "candidate_name": resume.candidate_name,
            "file_name": resume.file_name,
            "file_type": resume.file_type,
            "parsing_status": resume.parsing_status,
            "confidence": resume.confidence,
            "created_at": resume.created_at,
        }
        for resume in resumes
    ]


@router.post("/upload")
async def upload_resume(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
):
    """Upload and parse a PDF or DOCX resume."""

    try:
        file_bytes = await file.read(MAX_FILE_SIZE + 1)

        if len(file_bytes) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="File exceeds the 10 MB upload limit.",
            )

        resume = save_resume(
            db=db,
            file_bytes=file_bytes,
            filename=file.filename or "",
        )

        return {
            "message": "Resume uploaded and parsed successfully.",
            "resume": {
                "id": resume.id,
                "candidate_name": resume.candidate_name,
                "candidate_email": resume.candidate_email,
                "file_name": resume.file_name,
                "file_type": resume.file_type,
                "parsing_status": resume.parsing_status,
                "confidence": resume.confidence,
                "created_at": resume.created_at,
            },
        }

    except HTTPException:
        raise

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    finally:
        await file.close()


@router.get("/{resume_id}")
def get_resume(
    resume_id: int,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
):
    """Get resume metadata and extracted page-level content."""

    resume = db.scalar(
        select(Resume).where(Resume.id == resume_id)
    )

    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="Resume not found.",
        )

    sections = db.scalars(
        select(ResumeSection)
        .where(ResumeSection.resume_id == resume_id)
        .order_by(ResumeSection.page_number)
    ).all()

    return {
        "resume": {
            "id": resume.id,
            "candidate_name": resume.candidate_name,
            "candidate_email": resume.candidate_email,
            "file_name": resume.file_name,
            "file_type": resume.file_type,
            "parsing_status": resume.parsing_status,
            "confidence": resume.confidence,
            "created_at": resume.created_at,
        },
        "extracted_text": resume.extracted_text,
        "sections": [
            {
                "id": section.id,
                "section_type": section.section_type,
                "page_number": section.page_number,
                "source_method": section.source_method,
                "confidence": section.confidence,
                "content": section.content,
            }
            for section in sections
        ],
    }


@router.delete("/{resume_id}")
def delete_resume(
    resume_id: int,
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
):
    """Permanently erase candidate data and dependent ranking results."""
    from backend.app.services.privacy import delete_candidate

    return delete_candidate(db, resume_id, actor_id=admin.id)
