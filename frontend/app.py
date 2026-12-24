"""Authenticated Streamlit recruiter dashboard for the ATS API."""

import os

import requests
import streamlit as st


API_URL = os.environ.get("ATS_API_URL", "http://127.0.0.1:8000").rstrip("/")
st.set_page_config(page_title="Advanced Agentic ATS", page_icon="◈", layout="wide")


def api_request(method, path, *, token=None, **kwargs):
    headers = kwargs.pop("headers", {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = requests.request(
        method,
        f"{API_URL}{path}",
        headers=headers,
        timeout=60,
        **kwargs,
    )
    if not response.ok:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise RuntimeError(f"API {response.status_code}: {detail}")
    return response.json() if response.content else None


def login_panel():
    st.title("Advanced Agentic ATS")
    st.caption("Evidence-grounded candidate review for recruiters")
    with st.form("login"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", type="primary")
    if submitted:
        try:
            payload = api_request(
                "POST",
                "/api/v1/auth/token",
                data={"username": email, "password": password},
            )
            identity = api_request("GET", "/api/v1/auth/me", token=payload["access_token"])
            st.session_state.token = payload["access_token"]
            st.session_state.user = identity
            st.rerun()
        except Exception as exc:
            st.error(str(exc))


def job_dashboard(token):
    st.subheader("Jobs")
    with st.expander("Create a job", expanded=True):
        with st.form("create_job"):
            title = st.text_input("Title (optional; extracted from description if blank)")
            description = st.text_area("Job description", height=190)
            required_skills = st.text_input(
                "Required skills (comma-separated, optional)",
                help="Enter the skills candidates must have. Leave blank to use heuristic extraction from the description.",
            )
            create = st.form_submit_button("Save job", type="primary")
        if create:
            try:
                payload = {"description": description}
                if title.strip():
                    payload["title"] = title.strip()
                if required_skills.strip():
                    payload["required_skills"] = [
                        skill.strip()
                        for skill in required_skills.split(",")
                        if skill.strip()
                    ]
                created = api_request("POST", "/api/v1/jobs", token=token, json=payload)
                st.success(f"Created {created['title']} (job #{created['id']}).")
            except Exception as exc:
                st.error(str(exc))

    try:
        jobs = api_request("GET", "/api/v1/jobs", token=token)
        if jobs:
            st.dataframe(
                [{"ID": job["id"], "Title": job["title"], "Status": job["status"],
                  "Required skills": ", ".join(job["required_skills"]),
                  "Created": job["created_at"]} for job in jobs],
                hide_index=True,
                alt="Saved jobs with status and required skills",
            )
        else:
            st.info("No jobs yet. Create one above to begin.")

        if jobs:
            with st.expander("Edit a job's required skills"):
                job_labels = {f"#{job['id']} · {job['title']}": job for job in jobs}
                selected = st.selectbox(
                    "Job to update",
                    list(job_labels),
                    key="requirements_job_selection",
                )
                selected_job = job_labels[selected]
                skill_text = st.text_input(
                    "Required skills (comma-separated)",
                    value=", ".join(selected_job["required_skills"]),
                    key=f"required_skills_{selected_job['id']}",
                )
                if st.button("Save required skills", key="save_job_requirements"):
                    skills = [item.strip() for item in skill_text.split(",") if item.strip()]
                    try:
                        updated = api_request(
                            "PATCH",
                            f"/api/v1/jobs/{selected_job['id']}/requirements",
                            token=token,
                            json={"required_skills": skills},
                        )
                        st.success(
                            f"Saved requirements for job #{updated['id']}: "
                            f"{', '.join(updated['required_skills'])}"
                        )
                    except Exception as exc:
                        st.error(str(exc))
    except Exception as exc:
        st.error(str(exc))


def upload_panel(token):
    st.subheader("Resume intake")
    files = st.file_uploader(
        "Upload PDF or DOCX resumes (10 MB maximum per file)",
        type=["pdf", "docx"],
        accept_multiple_files=True,
    )
    if st.button("Upload selected resumes", disabled=not files):
        with st.spinner("Uploading and parsing resumes…"):
            for uploaded in files or []:
                try:
                    result = api_request(
                        "POST",
                        "/api/v1/resumes/upload",
                        token=token,
                        files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type)},
                    )
                    resume = result["resume"]
                    st.success(
                        f"Parsed {resume['file_name']} (resume #{resume['id']}, "
                        f"confidence {resume['confidence']})."
                    )
                except Exception as exc:
                    st.error(f"{uploaded.name}: {exc}")


def candidate_management(token, role):
    st.subheader("Candidate records")
    try:
        resumes = api_request("GET", "/api/v1/resumes?limit=200", token=token)
    except Exception as exc:
        st.error(str(exc))
        return
    if not resumes:
        st.info("No resumes have been uploaded.")
        return
    st.dataframe(
        [{"ID": item["id"], "Candidate": item["candidate_name"] or "Unidentified",
          "File": item["file_name"], "Type": item["file_type"],
          "Parse status": item["parsing_status"], "Confidence": item["confidence"],
          "Received": item["created_at"]} for item in resumes],
        hide_index=True,
        alt="Candidate resume intake records without contact details or resume text",
    )
    if role != "admin":
        st.caption("Candidate data deletion is restricted to administrators.")
        return
    candidate_map = {
        f"#{item['id']} · {item['candidate_name'] or item['file_name']}": item
        for item in resumes
    }
    selected = st.selectbox("Candidate record", list(candidate_map), key="delete_candidate_id")
    target = candidate_map[selected]
    confirm = st.checkbox(
        f"Permanently delete candidate #{target['id']} and associated resume data",
        key=f"confirm_candidate_delete_{target['id']}",
    )
    if st.button("Delete candidate data", disabled=not confirm, type="secondary"):
        try:
            with st.spinner("Deleting candidate data and linked ranking records…"):
                deleted = api_request(
                    "DELETE", f"/api/v1/resumes/{target['id']}", token=token
                )
            st.success(
                f"Candidate #{deleted['resume_id']} deleted. Source file: "
                f"{deleted['source_file_status']}. Audit event #{deleted['audit_log_id']}."
            )
            st.rerun()
        except Exception as exc:
            st.error(str(exc))


def candidate_review(token):
    st.subheader("Candidate ranking")
    try:
        jobs = api_request("GET", "/api/v1/jobs", token=token)
    except Exception as exc:
        st.error(str(exc))
        return
    if not jobs:
        st.info("Create a job before ranking candidates.")
        return

    job_by_label = {f"#{job['id']} · {job['title']}": job for job in jobs}
    with st.form("rank"):
        selected_label = st.selectbox("Job", list(job_by_label))
        selected_job = job_by_label[selected_label]
        required = selected_job["required_skills"]
        st.caption(
            "Saved required skills: "
            + (", ".join(required) if required else "none; edit this job before ranking")
        )
        retrieval = st.selectbox(
            "Retrieval mode",
            ["hybrid", "bm25"],
            help="Hybrid requires locally cached MiniLM weights. BM25 works without model files.",
        )
        rerank = st.checkbox(
            "Cross-encoder rerank top candidates",
            value=(retrieval == "hybrid"),
            help="Requires locally cached cross-encoder weights.",
        )
        run = st.form_submit_button("Run ranking", type="primary")
    if run:
        try:
            job = job_by_label[selected_label]
            with st.spinner("Retrieving and scoring candidates…"):
                payload = api_request(
                    "POST",
                    f"/api/v1/jobs/{job['id']}/rankings",
                    token=token,
                    json={"retrieval_mode": retrieval, "rerank": rerank},
                )
            st.session_state.last_run = payload["run_id"]
            st.session_state.last_results = payload["results"]
        except Exception as exc:
            st.error(str(exc))

    results = st.session_state.get("last_results", [])
    if results:
        st.caption(f"Run #{st.session_state.last_run} · human review is required")
        for candidate in results:
            with st.container(border=True):
                name = candidate["candidate_name"] or f"Resume #{candidate['resume_id']}"
                st.markdown(f"### {candidate['rank']}. {name}")
                st.metric("Baseline score", f"{candidate['score'] * 100:.1f}%")
                missing = candidate.get("missing_required_skills", [])
                st.caption(
                    "Missing required skills: " + (", ".join(missing) if missing else "none detected")
                )
                st.caption(
                    f"Retrieval: {candidate['retrieval_method']} · "
                    f"Reranker: {candidate['reranker'] or 'not used'} · "
                    f"Decision: {candidate['human_decision']}"
                )
                score_cols = st.columns(5)
                labels = {
                    "required_skills": "Required skills",
                    "semantic_relevance": "Semantic relevance",
                    "experience_relevance": "Experience",
                    "education": "Education",
                    "preferred_skills": "Preferred skills",
                }
                for column, (key, label) in zip(score_cols, labels.items()):
                    value = candidate["breakdown"].get(key)
                    column.metric(label, "—" if value is None else f"{value * 100:.0f}%")
                st.write(candidate["explanation"])
                with st.expander("Resume evidence"):
                    quotes = [item for item in candidate["evidence"] if item.get("quote")]
                    if not quotes:
                        st.caption("No matching text evidence was extracted.")
                    for item in quotes:
                        source = item.get("source", {})
                        location = source.get("page_number")
                        detail = f" · page {location}" if location else ""
                        st.markdown(f"**{item['type'].replace('_', ' ').title()}{detail}:** {item['quote']}")
                with st.form(f"decision_{candidate['result_id']}"):
                    decision = st.selectbox(
                        "Recruiter decision",
                        ["needs_review", "approved", "rejected"],
                        key=f"decision_choice_{candidate['result_id']}",
                    )
                    comments = st.text_input("Review comments")
                    submit = st.form_submit_button("Record review")
                if submit:
                    try:
                        api_request(
                            "POST",
                            f"/api/v1/ranking-results/{candidate['result_id']}/decision",
                            token=token,
                            json={"decision": decision, "comments": comments or None},
                        )
                        candidate["human_decision"] = decision
                        st.success("Review saved to the audit trail.")
                    except Exception as exc:
                        st.error(str(exc))


def registry_and_audit(token):
    st.subheader("Model registry")
    try:
        models = api_request("GET", "/api/v1/models", token=token)
        if models:
            st.dataframe(
                [{"Name": item["name"], "Version": item["version"],
                  "Task": item["task"], "Provider": item["provider"],
                  "Status": item["status"], "Metadata": item["metadata"]}
                 for item in models],
                hide_index=True,
                alt="Registered model versions and their tasks and status",
            )
        else:
            st.info("No model versions have been registered yet.")
    except Exception as exc:
        st.error(str(exc))

    st.subheader("Recent audit events")
    try:
        events = api_request("GET", "/api/v1/audit?limit=100", token=token)
        st.dataframe(
            [{"Time": item["created_at"], "Actor": item["actor_id"],
              "Action": item["action"], "Entity": item["entity_type"],
              "Entity ID": item["entity_id"], "Details": item["details"]}
             for item in events],
            hide_index=True,
            alt="Recent recruiter and candidate privacy audit events",
        )
    except Exception as exc:
        st.info(f"Audit view requires administrator role. {exc}")


def main():
    if not st.session_state.get("token"):
        login_panel()
        return

    st.title("Advanced Agentic ATS")
    st.caption("Recruiter workspace · evidence-first decision support")
    identity = st.session_state.get("user", {})
    role = identity.get("role", "recruiter")
    st.sidebar.caption(f"Signed in as {identity.get('email', 'recruiter')} ({role})")
    if st.sidebar.button("Sign out"):
        st.session_state.clear()
        st.rerun()
    st.sidebar.caption(f"API: {API_URL}")

    jobs_tab, intake_tab, ranking_tab, admin_tab = st.tabs(
        ["Jobs", "Resume intake", "Candidates", "Models & audit"]
    )
    with jobs_tab:
        job_dashboard(st.session_state.token)
    with intake_tab:
        upload_panel(st.session_state.token)
    with ranking_tab:
        candidate_management(st.session_state.token, role)
        candidate_review(st.session_state.token)
    with admin_tab:
        registry_and_audit(st.session_state.token)


if __name__ == "__main__":
    main()
