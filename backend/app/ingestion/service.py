
import hashlib
import re
import zipfile
from io import BytesIO
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database.models import Resume, ResumeSection
from backend.app.ingestion.parser import extract_resume


PROJECT_ROOT = Path(__file__).resolve().parents[3]
RESUME_DIR = PROJECT_ROOT / "data" / "resumes"

MAX_FILE_SIZE = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".docx"}


def _validate_file(file_bytes: bytes, filename: str) -> str:
    """Validate filename, size, extension and file signature."""

    if not filename or not filename.strip():
        raise ValueError("A valid filename is required.")

    if not file_bytes:
        raise ValueError("Uploaded file is empty.")

    if len(file_bytes) > MAX_FILE_SIZE:
        raise ValueError("File size exceeds the 10 MB limit.")

    safe_name = Path(filename).name
    extension = Path(safe_name).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("Only PDF and DOCX files are supported.")

    if extension == ".pdf":
        if not file_bytes.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF file.")

    elif extension == ".docx":
        try:
            with zipfile.ZipFile(BytesIO(file_bytes)) as archive:
                if "word/document.xml" not in archive.namelist():
                    raise ValueError("Invalid DOCX document.")
        except zipfile.BadZipFile as exc:
            raise ValueError("Invalid DOCX file.") from exc

    return extension


def save_resume(
    db: Session,
    file_bytes: bytes,
    filename: str,
    uploaded_by: int | None = None,
) -> Resume:
    """
    Validate, parse and store a resume.

    Saves the original file and its extracted page-level content.
    Removes the saved file if the database transaction fails.
    """

    extension = _validate_file(file_bytes, filename)

    file_hash = hashlib.sha256(file_bytes).hexdigest()

    existing_resume = db.scalar(
        select(Resume).where(Resume.file_hash == file_hash)
    )

    if existing_resume:
        raise ValueError(
            f"This resume already exists (resume ID: {existing_resume.id})."
        )

    # Extract text before saving the original file.
    parsed = extract_resume(file_bytes, extension)

    if not parsed["text"].strip():
        raise ValueError(
            "No readable text was found in this resume."
        )

    RESUME_DIR.mkdir(parents=True, exist_ok=True)

    stored_filename = f"{file_hash}{extension}"
    file_path = RESUME_DIR / stored_filename

    relative_path = Path("data") / "resumes" / stored_filename

    # Store the original resume.
    file_path.write_bytes(file_bytes)

    try:
        resume = Resume(
            candidate_name=parsed["candidate_name"],
            candidate_email=parsed["candidate_email"],
            file_name=Path(filename).name,
            file_path=str(relative_path),
            file_hash=file_hash,
            file_type=extension.lstrip("."),
            extracted_text=parsed["text"],
            parsing_status="completed",
            confidence=parsed["confidence"],
            uploaded_by=uploaded_by,
        )

        db.add(resume)
        db.flush()

        for page in parsed["pages"]:
            if not page["content"].strip():
                continue

            section = ResumeSection(
                resume_id=resume.id,
                section_type="page",
                content=page["content"],
                page_number=page["page_number"],
                source_method=page["source_method"],
                confidence=page["confidence"],
            )

            db.add(section)

        db.commit()
        db.refresh(resume)

        return resume

    except Exception:
        db.rollback()

        if file_path.exists():
            file_path.unlink()

        raise
