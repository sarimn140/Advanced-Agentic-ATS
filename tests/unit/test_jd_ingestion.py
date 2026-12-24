import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database.database import Base, get_db
from backend.app.database.models import AuditLog, Job, ModelRegistry
from backend.app.main import app
from backend.app.security import get_current_user
from backend.app.services.jd_extractor import extract_job_description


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


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1, role="recruiter")

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


SAMPLE_JD = """
Python Developer

Required:
- Develop REST APIs using Python and FastAPI.
- Work with SQL databases.
- Collaborate with the development team.

Preferred:
- Experience with Docker and AWS.

Requirements:
Bachelor's degree in Computer Science.
Minimum 2 years of experience.
"""


def test_jd_extraction():
    result = extract_job_description(SAMPLE_JD)

    assert result["title"] == "Python Developer"
    assert "python" in result["required_skills"]
    assert "fastapi" in result["required_skills"]
    assert "docker" in result["preferred_skills"]
    assert result["min_experience_years"] == 2
    assert "Bachelor's degree in Computer Science" in (
        result["education_requirements"]
    )
    assert result["extraction_method"] == "rule_based_heuristic"


def test_empty_jd_rejected():
    with pytest.raises(ValueError):
        extract_job_description("")


def test_jd_api_create(client, db_session):
    response = client.post(
        "/api/v1/jobs",
        json={"description": SAMPLE_JD},
    )

    assert response.status_code == 201

    data = response.json()

    assert data["title"] == "Python Developer"
    assert data["status"] == "draft"
    assert "python" in data["required_skills"]
    assert data["min_experience_years"] == 2
    assert data["extraction_metadata"]["method"] == (
        "rule_based_heuristic"
    )

    saved_job = db_session.scalar(
        select(Job).where(Job.id == data["id"])
    )

    assert saved_job is not None
    assert saved_job.title == "Python Developer"


def test_jd_manual_fields_override_extraction(client):
    response = client.post(
        "/api/v1/jobs",
        json={
            "title": "Senior Python Engineer",
            "description": SAMPLE_JD,
            "required_skills": ["python", "fastapi"],
            "min_experience_years": 5,
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["title"] == "Senior Python Engineer"
    assert data["required_skills"] == ["python", "fastapi"]
    assert data["min_experience_years"] == 5

    assert "title" in (
        data["extraction_metadata"]["manual_overrides"]
    )


def test_job_requirements_can_be_explicitly_updated_and_audited(client, db_session):
    created = client.post(
        "/api/v1/jobs",
        json={
            "title": "Python Developer",
            "description": "Backend API development and database management.",
        },
    )
    assert created.status_code == 201
    job_id = created.json()["id"]
    assert created.json()["required_skills"] == ["api development"]

    updated = client.patch(
        f"/api/v1/jobs/{job_id}/requirements",
        json={"required_skills": ["Python", "FastAPI", "SQL", "Git"]},
    )

    assert updated.status_code == 200, updated.text
    assert updated.json()["required_skills"] == ["Python", "FastAPI", "SQL", "Git"]
    assert "required_skills" in updated.json()["extraction_metadata"]["manual_overrides"]
    event = db_session.query(AuditLog).filter_by(action="job_requirements_updated").one()
    assert event.entity_id == str(job_id)
    assert json.loads(event.details)["required_skills"] == ["Python", "FastAPI", "SQL", "Git"]


@pytest.mark.parametrize(
    "skills",
    [[], ["Python", " python "], ["Python", ""]],
)
def test_job_requirement_updates_reject_empty_or_duplicate_skills(client, skills):
    created = client.post(
        "/api/v1/jobs",
        json={"description": "Backend API development and database management."},
    )
    response = client.patch(
        f"/api/v1/jobs/{created.json()['id']}/requirements",
        json={"required_skills": skills},
    )
    assert response.status_code == 422


def test_jd_list_and_detail(client):
    created = client.post(
        "/api/v1/jobs",
        json={"description": SAMPLE_JD},
    )

    job_id = created.json()["id"]

    listing = client.get("/api/v1/jobs")
    detail = client.get(f"/api/v1/jobs/{job_id}")

    assert listing.status_code == 200
    assert len(listing.json()) == 1
    assert detail.status_code == 200
    assert detail.json()["id"] == job_id


def test_jd_not_found(client):
    response = client.get("/api/v1/jobs/9999")

    assert response.status_code == 404


def test_invalid_experience_range(client):
    response = client.post(
        "/api/v1/jobs",
        json={
            "description": SAMPLE_JD,
            "min_experience_years": 5,
            "max_experience_years": 2,
        },
    )

    assert response.status_code == 422


def test_model_registry_persists_version_task_cost_and_latency(client, db_session):
    payload = {
        "name": "all-MiniLM-L6-v2",
        "version": "1.0",
        "task": "semantic_embedding",
        "provider": "sentence-transformers",
        "metadata": {"cost_per_1000": 0, "latency_ms_p95": 12.5},
    }
    created = client.post("/api/v1/models", json=payload)

    assert created.status_code == 201
    assert created.json()["metadata"] == payload["metadata"]
    saved_model = db_session.get(ModelRegistry, created.json()["id"])
    assert saved_model is not None
    assert saved_model.metadata_json == json.dumps(payload["metadata"])
    assert client.get("/api/v1/models").json() == [created.json()]

    duplicate = client.post("/api/v1/models", json=payload)
    assert duplicate.status_code == 409


def test_model_registry_requires_authentication(client):
    app.dependency_overrides.pop(get_current_user)
    assert client.get("/api/v1/models").status_code == 401


def test_model_registry_validates_registration_payload(client):
    response = client.post(
        "/api/v1/models",
        json={"name": "", "version": "1", "task": "embedding", "provider": "local"},
    )
    assert response.status_code == 422
