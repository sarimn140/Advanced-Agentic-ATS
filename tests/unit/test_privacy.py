import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database.database import Base, get_db
from backend.app.database.models import (
    Approval,
    AuditLog,
    Job,
    RankingResult,
    RankingRun,
    Resume,
    ResumeEmbedding,
    ResumeSection,
    User,
)
from backend.app.main import app
from backend.app.security import get_current_user, hash_password
from backend.app.services import privacy


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def authenticated_client(db_session):
    user = SimpleNamespace(id=1, role="admin", email="admin@example.test")

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def test_login_issues_signed_token_and_rejects_wrong_password(db_session, monkeypatch):
    monkeypatch.setenv("ATS_SECRET_KEY", "test-signing-secret-long-enough-123456")
    user = User(
        email="admin@example.test",
        full_name="ATS Admin",
        password_hash=hash_password("a-long-test-password"),
        role="admin",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            token_response = client.post(
                "/api/v1/auth/token",
                data={"username": "admin@example.test", "password": "a-long-test-password"},
            )
            assert token_response.status_code == 200
            token = token_response.json()["access_token"]
            identity = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
            assert identity.status_code == 200
            assert identity.json()["role"] == "admin"

            rejected = client.post(
                "/api/v1/auth/token",
                data={"username": "admin@example.test", "password": "wrong-password"},
            )
            assert rejected.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_candidate_deletion_removes_file_and_dependent_records(
    authenticated_client, db_session, tmp_path, monkeypatch
):
    monkeypatch.setattr(privacy, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(privacy, "RESUME_DIR", tmp_path)
    source = tmp_path / "candidate.pdf"
    source.write_bytes(b"candidate private source")

    user = User(
        id=1, email="admin@example.test", full_name="Admin",
        password_hash=hash_password("another-long-test-password"), role="admin",
    )
    job = Job(title="Engineer", description="Python engineer role")
    db_session.add_all([user, job])
    db_session.flush()
    resume = Resume(
        candidate_name="Candidate Person",
        file_name="candidate.pdf",
        file_path="candidate.pdf",
        file_hash="c" * 64,
        file_type="pdf",
        extracted_text="Python engineer",
        parsing_status="completed",
    )
    db_session.add(resume)
    db_session.flush()
    section = ResumeSection(
        resume_id=resume.id, section_type="page", content="Python engineer",
        page_number=1, source_method="pymupdf", confidence=0.9,
    )
    run = RankingRun(job_id=job.id, status="completed")
    db_session.add_all([section, run])
    db_session.flush()
    result = RankingResult(
        ranking_run_id=run.id,
        resume_id=resume.id,
        rank=1,
        total_score=0.8,
        score_breakdown="{}",
        evidence="[]",
    )
    db_session.add(result)
    db_session.flush()
    approval = Approval(
        ranking_result_id=result.id,
        reviewer_id=user.id,
        decision="needs_review",
    )
    embedding = ResumeEmbedding(
        resume_id=resume.id,
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        content_hash="d" * 64,
        dimensions=2,
        embedding_json=json.dumps([1.0, 0.0]),
    )
    db_session.add_all([approval, embedding])
    db_session.commit()
    resume_id = resume.id

    response = authenticated_client.delete(f"/api/v1/resumes/{resume_id}")

    assert response.status_code == 200, response.text
    assert response.json()["source_file_status"] == "deleted"
    assert not source.exists()
    assert db_session.get(Resume, resume_id) is None
    assert db_session.query(ResumeSection).count() == 0
    assert db_session.query(ResumeEmbedding).count() == 0
    assert db_session.query(RankingResult).count() == 0
    assert db_session.query(Approval).count() == 0
    event = db_session.query(AuditLog).filter_by(action="candidate_deleted").one()
    assert event.actor_id == user.id
    assert event.entity_id == str(resume_id)


def test_resume_list_is_authenticated_and_excludes_contact_and_resume_text(
    authenticated_client, db_session
):
    resume = Resume(
        candidate_name="Candidate Person",
        candidate_email="private@example.test",
        file_name="candidate.pdf",
        file_path="data/resumes/candidate.pdf",
        file_hash="l" * 64,
        file_type="pdf",
        extracted_text="Private resume body",
        parsing_status="completed",
    )
    db_session.add(resume)
    db_session.commit()

    response = authenticated_client.get("/api/v1/resumes")

    assert response.status_code == 200
    assert response.json() == [{
        "id": resume.id,
        "candidate_name": "Candidate Person",
        "file_name": "candidate.pdf",
        "file_type": "pdf",
        "parsing_status": "completed",
        "confidence": None,
        "created_at": response.json()[0]["created_at"],
    }]
    assert "private@example.test" not in response.text
    assert "Private resume body" not in response.text


def test_delete_refuses_path_outside_managed_resume_directory(
    authenticated_client, db_session, tmp_path, monkeypatch
):
    monkeypatch.setattr(privacy, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(privacy, "RESUME_DIR", tmp_path / "managed")
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"do not delete")
    resume = Resume(
        file_name="outside.pdf", file_path="outside.pdf", file_hash="o" * 64,
        file_type="pdf", parsing_status="completed",
    )
    db_session.add(resume)
    db_session.commit()

    response = authenticated_client.delete(f"/api/v1/resumes/{resume.id}")

    assert response.status_code == 409
    assert outside.read_bytes() == b"do not delete"
    assert db_session.get(Resume, resume.id) is not None


def test_recruiter_cannot_delete_candidate(db_session):
    recruiter = SimpleNamespace(id=2, role="recruiter")

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: recruiter
    try:
        with TestClient(app) as client:
            response = client.delete("/api/v1/resumes/1")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 403


def test_candidate_data_endpoints_require_bearer_token(db_session):
    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/jobs")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 401
