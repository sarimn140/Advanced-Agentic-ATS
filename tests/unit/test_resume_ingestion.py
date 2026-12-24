
import io

import pymupdf
import pytest
from docx import Document
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database.database import Base
from backend.app.database import models
from backend.app.database.models import Resume, ResumeSection
from backend.app.ingestion.parser import extract_resume
from backend.app.ingestion import service


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(engine)

    TestingSession = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    session = TestingSession()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def create_pdf():
    document = pymupdf.open()
    page = document.new_page()

    page.insert_text(
        (50, 50),
        "Shahzaib Ahmad\n"
        "shahzaib.test@example.com\n"
        "Computer Science student with Python, SQL, "
        "FastAPI and machine learning experience.",
    )

    file_bytes = document.tobytes()
    document.close()

    return file_bytes


def create_docx():
    document = Document()

    document.add_paragraph("Shahzaib Ahmad")
    document.add_paragraph("shahzaib.test@example.com")
    document.add_paragraph(
        "Computer Science student experienced in Python, "
        "SQL, FastAPI and software development."
    )

    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Skill"
    table.cell(0, 1).text = "Python"

    output = io.BytesIO()
    document.save(output)

    return output.getvalue()


def test_pdf_parser():
    result = extract_resume(create_pdf(), ".pdf")

    assert "Shahzaib Ahmad" in result["text"]
    assert result["candidate_name"] == "Shahzaib Ahmad"
    assert result["candidate_email"] == "shahzaib.test@example.com"
    assert result["pages"][0]["source_method"] == "pymupdf"
    assert result["confidence"] > 0


def test_docx_parser():
    result = extract_resume(create_docx(), ".docx")

    assert "Shahzaib Ahmad" in result["text"]
    assert "Python" in result["text"]
    assert result["candidate_email"] == "shahzaib.test@example.com"
    assert result["pages"][0]["source_method"] == "python_docx"


def test_resume_database_storage(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(service, "RESUME_DIR", tmp_path)

    file_bytes = create_docx()

    resume = service.save_resume(
        db=db_session,
        file_bytes=file_bytes,
        filename="sample_resume.docx",
    )

    assert resume.id is not None
    assert resume.parsing_status == "completed"
    assert resume.candidate_name == "Shahzaib Ahmad"
    assert resume.candidate_email == "shahzaib.test@example.com"

    saved_file = tmp_path / f"{resume.file_hash}.docx"
    assert saved_file.exists()

    sections = db_session.scalars(
        select(ResumeSection).where(
            ResumeSection.resume_id == resume.id
        )
    ).all()

    assert len(sections) == 1
    assert sections[0].source_method == "python_docx"
    assert "Python" in sections[0].content


def test_duplicate_resume_rejected(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(service, "RESUME_DIR", tmp_path)

    file_bytes = create_docx()

    service.save_resume(
        db=db_session,
        file_bytes=file_bytes,
        filename="first_resume.docx",
    )

    with pytest.raises(ValueError, match="already exists"):
        service.save_resume(
            db=db_session,
            file_bytes=file_bytes,
            filename="duplicate_resume.docx",
        )


def test_invalid_file_rejected():
    with pytest.raises(ValueError, match="Only PDF and DOCX"):
        extract_resume(b"invalid content", ".txt")
