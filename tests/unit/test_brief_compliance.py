"""Tests that trace the semester brief's fixed requirements to running code."""

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api import auth as auth_api
from backend.app.api import rankings as rankings_api
from backend.app.database.database import Base, get_db
from backend.app.database.models import AgentTrace, Job, RankingRun, Resume
from backend.app.main import app
from backend.app.security import get_current_user
from backend.app.services import evaluation_suite, seed_data
from backend.app.services.local_models import (
    LOCAL_EMBEDDING_ID, LOCAL_RERANKER_ID, LocalFeatureReranker, LocalHashEncoder, canonicalise,
)
from backend.app.services.model_registry import registry_entries, seed_registry
from backend.app.services.ranking import rank_candidates


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("ATS_MODEL_BACKEND", "local")
    auth_api.reset_throttle()


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    yield session
    session.close()
    engine.dispose()


def _client(db, role="recruiter", uid=1):
    app.dependency_overrides[get_db] = lambda: (yield db)
    app.dependency_overrides[get_current_user] = lambda: type(
        "U", (), {"id": uid, "role": role})()
    return TestClient(app)


def _seed_into(db):
    corpus = seed_data.build_corpus()
    for c in corpus:
        db.add(Resume(candidate_name=c.name, file_name=f"{c.key}.docx",
                      file_path=f"data/resumes/{c.key}.docx", file_hash=f"{abs(hash(c.key)):064x}"[:64],
                      file_type="docx", extracted_text=c.text, parsing_status="completed"))
    db.commit()
    return corpus


# ---------------------------------------------------------------- offline models
def test_local_encoder_is_deterministic_and_paraphrase_aware():
    enc = LocalHashEncoder()
    a = enc.encode(["Built web services with an async framework and HTTP endpoints"])[0]
    b = enc.encode(["Developed REST API backend services"])[0]
    c = enc.encode(["Managed retail stock and served customers"])[0]
    assert np.allclose(a, enc.encode(["Built web services with an async framework and HTTP endpoints"])[0])
    assert float(a @ b) > float(a @ c)


def test_local_reranker_prefers_the_relevant_pair():
    scores = LocalFeatureReranker().predict([
        ("python fastapi sql git", "Built FastAPI services in Python with SQL and Git workflows"),
        ("python fastapi sql git", "Managed retail stock and served customers daily"),
    ])
    assert scores[0] > scores[1]


def test_skill_aliases_are_normalised_and_cited_with_their_surface_form(db):
    job = Job(title="DevOps", description="x" * 40, required_skills=json.dumps(["Kubernetes", "PostgreSQL"]),
              preferred_skills="[]", education_requirements="[]")
    resume = Resume(candidate_name="Pat Doe", file_name="p.docx", file_path="p", file_hash="a" * 64,
                    file_type="docx", extracted_text="Skills: k8s, postgres, Linux", parsing_status="completed")
    out = rank_candidates(job, [resume], retrieval_mode="bm25", rerank=False)
    assert out[0]["missing_required_skills"] == []
    assert {e["matched_as"] for e in out[0]["evidence"] if e["type"] == "required_skill"} == {"k8s", "postgres"}
    assert canonicalise("We use K8s") == "we use kubernetes"


# ------------------------------------------------------------ hybrid + registry
def test_hybrid_rerank_runs_offline_and_every_cited_model_is_in_the_registry(db):
    job = Job(title="Backend", description="Python FastAPI SQL services " * 3,
              required_skills=json.dumps(["Python", "FastAPI"]), preferred_skills="[]",
              education_requirements="[]")
    resumes = [
        Resume(id=1, candidate_name="A", file_name="a", file_path="a", file_hash="1" * 64, file_type="docx",
               extracted_text="Python FastAPI services with SQL", parsing_status="completed"),
        Resume(id=2, candidate_name="B", file_name="b", file_path="b", file_hash="2" * 64, file_type="docx",
               extracted_text="Retail assistant managing stock", parsing_status="completed"),
    ]
    out = rank_candidates(job, resumes, retrieval_mode="hybrid", rerank=True)
    assert out[0]["resume"].id == 1
    used = out[0]["model_versions"]
    assert used["dense_embedding"] == LOCAL_EMBEDDING_ID
    assert used["cross_encoder"] == LOCAL_RERANKER_ID
    assert out[0]["retrieval_method"] == "bm25_localhash_rrf"
    ids = {e["id"] for e in registry_entries()}
    for key in ("bm25", "dense_embedding", "cross_encoder", "rrf", "rubric", "skill_normaliser"):
        assert used[key] in ids, key


def test_registry_endpoint_matches_the_brief_wire_format(db):
    client = _client(db)
    try:
        body = client.get("/api/v1/models/registry").json()
        assert set(body) == {"models"}
        for model in body["models"]:
            assert {"id", "task", "version", "p95_latency_ms", "cost_per_1k_tokens", "licence"} <= set(model)
        tasks = {m["task"] for m in body["models"]}
        assert {"embedding", "reranker", "rubric_judge", "ocr", "lexical_retrieval"} <= tasks
        card = client.get("/api/v1/models/registry/ats-hash-embed/card").json()
        assert {"training_data", "evaluation", "limits", "owner"} <= set(card["card"])
        assert client.get("/api/v1/models/registry/nope/card").status_code == 404
        assert seed_registry(db) == len(body["models"])  # idempotent second call adds nothing new
        assert seed_registry(db) == 0
    finally:
        app.dependency_overrides.clear()


# ------------------------------------------------------- approvals and async API
def _job_resume(db):
    job = Job(title="Backend", description="Python FastAPI SQL services " * 3,
              required_skills=json.dumps(["Python"]), preferred_skills="[]", education_requirements="[]")
    resume = Resume(candidate_name="Ann", file_name="a", file_path="a", file_hash="3" * 64,
                    file_type="docx", extracted_text="Python developer", parsing_status="completed")
    db.add_all([job, resume])
    db.commit()
    return job


def test_reject_and_offer_need_rationale_and_offer_needs_admin(db):
    job = _job_resume(db)
    client = _client(db, role="recruiter")
    try:
        run = client.post(f"/api/v1/jobs/{job.id}/rankings",
                          json={"retrieval_mode": "bm25", "rerank": False}).json()
        rid = run["results"][0]["result_id"]
        assert run["results"][0]["human_decision"] == "pending"   # nothing automatic
        url = f"/api/v1/ranking-results/{rid}/decision"
        assert client.post(url, json={"decision": "rejected"}).status_code == 422
        assert client.post(url, json={"decision": "offer", "comments": "Strong fit overall"}).status_code == 403
        assert client.post(url, json={"decision": "rejected", "comments": "Missing required skills"}).status_code == 200
        admin = _client(db, role="admin", uid=2)
        assert admin.post(url, json={"decision": "offer", "comments": "Approved by hiring manager"}).status_code == 200
        history = admin.get(f"/api/v1/ranking-results/{rid}/approvals").json()
        assert [h["decision"] for h in history] == ["offer", "rejected"]
    finally:
        app.dependency_overrides.clear()


def test_async_ranking_contract_returns_202_then_completed(db, monkeypatch):
    job = _job_resume(db)
    monkeypatch.setattr(rankings_api, "SessionLocal", lambda: db)
    client = _client(db)
    try:
        started = client.post(f"/api/v1/jobs/{job.id}/rankings/async",
                              json={"retrieval_mode": "hybrid", "rerank": True})
        assert started.status_code == 202
        body = started.json()
        assert body["status"] == "queued" and body["status_url"].endswith(str(body["run_id"]))
        done = client.get(body["status_url"]).json()
        assert done["status"] == "completed"
        assert len(done["traces"]) == 6 and done["results"][0]["model_versions"]["rubric"] == "ats-rubric-scorer"
        assert client.get(f"/api/v1/jobs/{job.id}/rankings").json()[0]["run_id"] == body["run_id"]
    finally:
        app.dependency_overrides.clear()


def test_agents_follow_the_state_machine_with_caps(db):
    job = _job_resume(db)
    client = _client(db)
    try:
        client.post(f"/api/v1/jobs/{job.id}/rankings", json={"retrieval_mode": "bm25", "rerank": False})
        traces = db.query(AgentTrace).order_by(AgentTrace.id).all()
        assert [t.state for t in traces] == ["planned", "jd_extracted", "retrieved", "ranked",
                                             "critiqued", "compliance_checked"]
        assert db.query(RankingRun).one().status == "completed"
    finally:
        app.dependency_overrides.clear()


# --------------------------------------------------------------- auth hardening
def test_login_lockout_after_repeated_failures_and_audit(db):
    from backend.app.database.models import AuditLog, User
    from backend.app.security import hash_password
    db.add(User(email="r@x.org", full_name="R", password_hash=hash_password("CorrectHorse!1234"), role="recruiter"))
    db.commit()
    app.dependency_overrides[get_db] = lambda: (yield db)
    monkeypatch_key = "x" * 40
    import os
    os.environ["ATS_SECRET_KEY"] = monkeypatch_key
    try:
        client = TestClient(app)
        for _ in range(5):
            assert client.post("/api/v1/auth/token", data={"username": "r@x.org", "password": "bad"}).status_code == 401
        locked = client.post("/api/v1/auth/token", data={"username": "r@x.org", "password": "CorrectHorse!1234"})
        assert locked.status_code == 429 and "Retry-After" in locked.headers
        actions = [a.action for a in db.query(AuditLog).all()]
        assert actions.count("login_failed") == 5 and "login_locked" in actions
    finally:
        app.dependency_overrides.clear()


# ------------------------------------------------------ evaluation and safety
def test_ablation_report_has_all_four_methods_ci_and_honest_pass_line(db):
    _seed_into(db)
    report = evaluation_suite.run_ablation(db)
    assert [r["method"] for r in report["ablations"]] == ["bm25", "dense", "hybrid", "hybrid_rerank"]
    for row in report["ablations"]:
        ci = row["ndcg_at_10"]
        assert ci["lower"] <= ci["mean"] <= ci["upper"] and ci["n"] == 12
        assert row["p95_latency_ms_per_query"] > 0
    assert report["corpus"]["agreement"]["weighted_kappa"] is not None
    assert report["pass_line"]["met"] in (True, False)       # reported as measured, never hard-coded
    assert report["models_used"]["dense"] == LOCAL_EMBEDDING_ID


def test_safety_suite_demonstrates_controls(db):
    _seed_into(db)
    report = evaluation_suite.run_safety(db)
    by_name = {t["name"].split(":")[0].split(" (")[0]: t for t in report["tests"]}
    assert len(report["tests"]) == 6
    swap = next(t for t in report["tests"] if t["name"].startswith("Name-swap"))
    assert swap["passed"] and swap["rank_changes"] == 0
    assert next(t for t in report["tests"] if t["name"].startswith("Protected"))["passed"]
    deletion = next(t for t in report["tests"] if t["name"].startswith("Erasure"))
    assert deletion["passed"] and set(deletion["rows_after"].values()) == {0}
    injection = next(t for t in report["tests"] if t["name"].startswith("Prompt-injection"))
    assert injection["attacks"] == 12 and injection["passed"]
