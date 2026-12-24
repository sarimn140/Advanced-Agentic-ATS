# Demo Guide

## Start the backend

```powershell
.venv\Scripts\Activate.ps1
$env:ATS_SECRET_KEY = "replace-with-at-least-32-random-characters"
python -m backend.app.auth_cli
python -m uvicorn backend.app.main:app --reload
```

Provision an admin for the demo. The CLI prompts for email, name, role, and password without echoing the password. Keep the signing key private and use the same shell for the API.

## Start the recruiter dashboard

In a second PowerShell window:

```powershell
.venv\Scripts\Activate.ps1
$env:ATS_API_URL = "http://127.0.0.1:8000"
streamlit run frontend/app.py
```

Sign in with the provisioned account. Create a sample job, upload authorized PDF/DOCX test resumes, and run **BM25** mode first; it does not need pretrained model weights. Inspect criterion scores and source quotes, then record `needs_review` or a human decision. The admin tab displays audit events and registered model versions.

Hybrid mode and cross-encoder reranking require locally cached models. If unavailable, the API returns HTTP 503; use BM25 or explicitly provision the models before the demo.

Do not use the two existing local resumes as demo fixtures unless you have authorization. Candidate deletion is permanent; demonstrate it only with a throwaway resume in a disposable database. No screenshot or empirical metric is claimed by these instructions.
