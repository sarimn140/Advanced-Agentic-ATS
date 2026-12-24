"""Seed the offline demo: users, 12 roles, 64 synthetic resumes, model registry.

    python -m backend.app.seed

Idempotent: running it twice does not duplicate anything. Resumes go through the
real ingestion pipeline (DOCX/PDF parsing, provenance, hashing), so the demo
exercises the same code path as a real upload. All people are fictional.
"""

import json
import sys
from io import BytesIO

from docx import Document
from sqlalchemy import select

from backend.app.database.database import DATA_DIR, SessionLocal
from backend.app.database.init_db import init_db
from backend.app.database.models import AuditLog, Job, User
from backend.app.ingestion.service import save_resume
from backend.app.security import hash_password
from backend.app.services import seed_data
from backend.app.services.model_registry import seed_registry

DEMO_PASSWORD = "DemoPassw0rd!2026"
DEMO_USERS = [
    ("admin@ats.demo", "Demo Admin", "admin"),
    ("recruiter@ats.demo", "Demo Recruiter", "recruiter"),
]


def _docx_bytes(text: str) -> bytes:
    doc = Document()
    for line in text.split("\n"):
        doc.add_paragraph(line)
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def _pdf_bytes(text: str) -> bytes:
    import fitz  # PyMuPDF

    pdf = fitz.open()
    page = pdf.new_page()
    y = 56
    for line in text.split("\n"):
        if y > 780:
            page = pdf.new_page()
            y = 56
        page.insert_text((56, y), line[:110], fontsize=10, fontname="helv")
        y += 14
    data = pdf.tobytes()
    pdf.close()
    return data


def seed(verbose: bool = True) -> dict:
    init_db()
    corpus = seed_data.build_corpus()
    db = SessionLocal()
    summary = {"users": 0, "jobs": 0, "resumes": 0, "skipped": 0, "models": 0}
    try:
        summary["models"] = seed_registry(db)
        for email, name, role in DEMO_USERS:
            if db.scalar(select(User).where(User.email == email)) is None:
                db.add(User(email=email, full_name=name, role=role,
                            password_hash=hash_password(DEMO_PASSWORD), is_active=True))
                summary["users"] += 1
        db.commit()
        admin = db.scalar(select(User).where(User.email == "admin@ats.demo"))
        admin_id = admin.id if admin else None

        for key, spec in seed_data.JOBS.items():
            if db.scalar(select(Job).where(Job.title == spec["title"])) is None:
                db.add(Job(
                    title=spec["title"], description=spec["description"],
                    required_skills=json.dumps(spec["required"]),
                    preferred_skills=json.dumps(spec["preferred"]),
                    min_experience_years=spec["years"], max_experience_years=None,
                    education_requirements=json.dumps([]),
                    responsibilities=json.dumps([]),
                    extraction_metadata=json.dumps(
                        {"method": "seed", "status": "demo", "seed_key": key}),
                    status="open", created_by=admin_id))
                summary["jobs"] += 1
        db.commit()

        for resume in corpus:
            data = _pdf_bytes(resume.text) if resume.fmt == "pdf" else _docx_bytes(resume.text)
            try:
                save_resume(db, data, f"{resume.key}.{resume.fmt}", uploaded_by=admin_id)
                summary["resumes"] += 1
            except ValueError:
                summary["skipped"] += 1  # already present (same content hash)
        if summary["resumes"]:
            db.add(AuditLog(action="demo_seeded", entity_type="system", entity_id="seed",
                            actor_id=admin_id, details=json.dumps(summary)))
            db.commit()
    finally:
        db.close()

    out = DATA_DIR / "evaluation"
    out.mkdir(parents=True, exist_ok=True)
    (out / "seed_manifest.json").write_text(seed_data.dump_manifest(corpus), encoding="utf-8")
    (out / "seed_qrels.json").write_text(json.dumps({
        "annotator_a": seed_data.qrels(corpus, "a"),
        "annotator_b": seed_data.qrels(corpus, "b"),
        "agreement": seed_data.cohens_kappa(corpus),
    }, indent=2), encoding="utf-8")
    if verbose:
        print(json.dumps(summary))
        print("Demo logins (same password for both): " + DEMO_PASSWORD)
        for email, _name, role in DEMO_USERS:
            print(f"  {role:9s} {email}")
    return summary


if __name__ == "__main__":
    seed()
    sys.exit(0)
