"""Build the formatted university project report in FINAL_PROJECT_REPORT.docx."""

import argparse
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "FINAL_PROJECT_REPORT.docx"
FONT = "Times New Roman"
BLACK = RGBColor(0, 0, 0)


def style_run(run, *, size=12, bold=False):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = BLACK
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)


def body(doc, text):
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    paragraph.paragraph_format.line_spacing = 1.5
    style_run(paragraph.add_run(text))
    return paragraph


def heading(doc, text, level=1):
    paragraph = doc.add_paragraph(style=f"Heading {level}")
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    paragraph.paragraph_format.line_spacing = 1.5
    style_run(paragraph.add_run(text), size=14, bold=True)
    return paragraph


def bullet(doc, text):
    paragraph = doc.add_paragraph(style="List Bullet")
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    paragraph.paragraph_format.line_spacing = 1.5
    style_run(paragraph.add_run(text))


def add_table(doc, headers, rows):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for cell, title in zip(table.rows[0].cells, headers):
        cell.text = title
    for row in rows:
        for cell, value in zip(table.add_row().cells, row):
            cell.text = value
    for row_index, row in enumerate(table.rows):
        for cell in row.cells:
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for paragraph in cell.paragraphs:
                paragraph.alignment = (
                    WD_ALIGN_PARAGRAPH.LEFT if row_index == 0
                    else WD_ALIGN_PARAGRAPH.JUSTIFY
                )
                paragraph.paragraph_format.line_spacing = 1.5
                for run in paragraph.runs:
                    style_run(run, size=12, bold=(row_index == 0))
    return table


def build_report():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Inches(8.27)
    section.page_height = Inches(11.69)
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)

    normal = doc.styles["Normal"]
    normal.font.name = FONT
    normal.font.size = Pt(12)
    normal.font.color.rgb = BLACK
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    normal.paragraph_format.line_spacing = 1.5
    for style_name in ("Heading 1", "Heading 2", "Heading 3"):
        style = doc.styles[style_name]
        style.font.name = FONT
        style.font.size = Pt(14)
        style.font.bold = True
        style.font.color.rgb = BLACK
        style._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
        style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        style.paragraph_format.line_spacing = 1.5

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(90)
    title.paragraph_format.line_spacing = 1.5
    style_run(title.add_run("ADVANCED AGENTIC\nAPPLICANT TRACKING SYSTEM"), size=18, bold=True)
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.line_spacing = 1.5
    style_run(subtitle.add_run("Project Design, Implementation, and Verification Report"), size=14, bold=True)
    for line in (
        "University Project",
        "Project: Advanced Agentic ATS",
        f"Report date: {date.today().isoformat()}",
        "Repository branch: master",
    ):
        paragraph = doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.line_spacing = 1.5
        style_run(paragraph.add_run(line))
    body(doc, "This report describes the implemented system and its verified limits. It does not claim experiments, screenshots, or pretrained-model results that were not produced.")
    doc.add_page_break()

    heading(doc, "Abstract")
    body(doc, "Advanced Agentic ATS is a CPU-first modular monolith for PDF/DOCX resume intake, scanned-document OCR, structured job-description management, evidence-linked candidate ranking, and recruiter review. Retrieval combines BM25 with optional local MiniLM embeddings through reciprocal rank fusion, with optional cross-encoder reranking. A fixed six-stage deterministic workflow records execution traces. JWT authentication, admin-controlled candidate deletion, and audit records support recruiter privacy controls. The current recorded automated test run passes 46 tests, with 0 failures and 0 skips. Notebook 5 records synthetic model-backed results; no human-labeled or production ranking validation is available.")

    heading(doc, "1. Project Objectives")
    body(doc, "The project targets a maintainable, demonstrable applicant tracking system for an 8 GB RAM, CPU-only Windows development environment. It preserves resume ingestion, makes job requirements structured, ranks candidates with explainable criteria, and requires human review for consequential outcomes.")
    for item in (
        "Preserve PDF/DOCX parsing, Tesseract OCR, input validation, duplicate detection, and existing SQLite records.",
        "Store job requirements, ranking runs, candidate results, approval decisions, model versions, and audit events.",
        "Use CPU-compatible, lazily loaded retrieval models and avoid implicit model downloads.",
        "Provide a recruiter dashboard connected to authenticated backend endpoints.",
        "Report measured facts separately from unavailable evaluation results.",
    ):
        bullet(doc, item)

    heading(doc, "2. System Architecture")
    body(doc, "The backend is a Python modular monolith. FastAPI exposes API routes; SQLAlchemy persists data in SQLite. Resume parsing uses PyMuPDF, python-docx, and optional Tesseract OCR. The retrieval/ranking service uses rank-bm25, NumPy, optional sentence-transformers, and the existing ranking models. A Streamlit client calls the same authenticated APIs. No microservices are required.")
    body(doc, "The optional embedding cache is keyed by resume ID and model name and stores a SHA-256 hash of the original extracted content. If the text changes, a new filtered feature-text vector replaces the previous cached vector. Contact and explicitly labeled protected-detail lines are filtered from ranking features; evidence is separately quoted from original source sections.")

    heading(doc, "3. Resume and Job Processing")
    body(doc, "PDF pages are parsed natively where possible. Pages with short/empty native text can use Tesseract; extracted sections retain page number, extraction method, and confidence. DOCX paragraphs and tables are read and saved as a page-less section. Validation limits files to PDF/DOCX, verifies signatures, enforces a 10 MB limit, and rejects duplicate file hashes.")
    body(doc, "Job descriptions are processed with deterministic heuristics for title, required/preferred skills, experience, education, and responsibilities. Recruiter-supplied fields override extracted values. The extraction method is recorded as heuristic; it is not described as an LLM extraction agent.")

    heading(doc, "4. Hybrid Retrieval and Explainable Ranking")
    body(doc, "BM25 performs lexical retrieval. Hybrid mode uses sentence-transformers/all-MiniLM-L6-v2 on CPU, combines BM25/dense rank lists with RRF (k=60), then can rerank the top candidates with cross-encoder/ms-marco-MiniLM-L-6-v2. Models load lazily and only from local cache. If dependencies or weights are unavailable, the API returns a clear HTTP 503; BM25-only mode remains usable.")
    add_table(doc, ["Criterion", "Baseline weight"], [
        ("Required skills", "35%"),
        ("Semantic relevance", "25%"),
        ("Experience", "20%"),
        ("Education", "10%"),
        ("Preferred skills", "10%"),
    ])
    body(doc, "Weights are configurable. When a job omits experience or education criteria, only available dimensions contribute and remaining weights are renormalized. Explanations include literal evidence quotes linked to resume section/page metadata where available. Candidate names and contact details are not scoring features. Scores are recommendations for review, not hiring decisions.")

    heading(doc, "5. Deterministic Agent Workflow")
    add_table(doc, ["Agent", "Responsibility"], [
        ("Planner", "Validates run options and specifies the fixed bounded stage plan."),
        ("JD Extractor", "Reads structured recruiter-overridable requirements already stored on the job."),
        ("Retriever", "Runs BM25/dense retrieval, RRF, and optional reranking."),
        ("Ranking", "Calculates configured score components and evidence."),
        ("Critic", "Checks score ranges and verifies skill/education evidence quotes occur in source text."),
        ("Compliance", "Checks feature allowlist and marks results for human review."),
    ])
    body(doc, "These are ordinary deterministic Python components, not autonomous LLM agents. Each stage writes an AgentTrace checkpoint. The state sequence is fixed, the total stage count is bounded, critic validation has one pass, and failures are traced.")

    heading(doc, "6. Security, Approval, and Privacy")
    body(doc, "Recruiter/admin accounts are provisioned through an interactive local CLI. Passwords are hashed with Argon2, and authenticated API calls use short-lived HS256 bearer tokens signed with ATS_SECRET_KEY. Candidate, job, model, and ranking APIs require authentication. Candidate deletion and audit/retention views require an admin role. Human decisions create Approval and actor-attributed audit records.")
    body(doc, "Candidate deletion stages the source-file rename, removes resume data, parsed sections, embeddings, ranking results, and linked approvals, and restores the file if the database transaction fails. Aggregate ranking runs/traces and audit history remain. Retention is report-only; no scheduled deletion runs. Explicit attribute filtering is useful but cannot guarantee against every proxy, so human review and future fairness evaluation remain necessary.")

    heading(doc, "7. Verification and Evaluation Status")
    body(doc, "Current recorded full test run: 46 passed, 0 failed, 0 skipped, with one Starlette/httpx TestClient deprecation warning. Tests cover ingestion, JD behavior, additive migration preservation, BM25/RRF ordering, embedding-cache plumbing/invalidation, reranking plumbing, scores/evidence, agent traces, authentication, approvals, candidate listing/deletion, evaluation metrics, and API persistence. Notebook JSON and all code cells compile. The FastAPI application startup and root/health endpoints were checked; browser-driven dashboard acceptance remains deferred.")
    body(doc, "On a Tesla T4, Notebook 5 recorded results for 12 synthetic queries and 96 candidates per query (1,152 rule-generated labels): BM25 Recall@50 0.859896, Dense Recall@50 0.995833, Hybrid Recall@50 0.936458, and Hybrid + Cross-Encoder nDCG@10 1.000000. These are synthetic measurements, not human-labeled or production validation. A separate local BM25 smoke run measured Recall@50 0.8599 (bootstrap 95% interval 0.7307–0.9635), nDCG@10 0.9980 (0.9940–1.0000), MRR 1.0000 (1.0000–1.0000), and p95 query latency 66.82 ms. Dense/hybrid injection sensitivity was not executed. Human-labeled evaluation and real-world ATS performance remain unavailable.")

    heading(doc, "8. Installation and Demonstration")
    body(doc, "Activate the existing Python 3.11 virtual environment, set ATS_SECRET_KEY to a private value with at least 32 characters, and provision an admin using python -m backend.app.auth_cli. Start the API with python -m uvicorn backend.app.main:app --reload. In a second shell set ATS_API_URL=http://127.0.0.1:8000 and start streamlit run frontend/app.py. Use BM25 mode for a demo without pretrained assets. Full setup and demo steps are documented in README.md and DEMO_GUIDE.md.")

    heading(doc, "9. Limitations and Future Work")
    for item in (
        "Provision/cache optional models and measure CPU inference only when hardware, storage, and network conditions permit.",
        "Evaluate retrieval/reranking with a consented labeled corpus; report confidence intervals and significance only where data supports them.",
        "Complete manual browser acceptance after implementation, add job archive controls, and verify candidate management interactions.",
        "Add versioned migrations, backups/restore procedures, concurrency control for embedding cache writes, and scheduled retention policy if required.",
        "Update report cover details to match university submission rules if they require additional fields.",
    ):
        bullet(doc, item)

    heading(doc, "Conclusion")
    body(doc, "The current repository provides working resume/JD APIs, explainable BM25 ranking, optional local model paths, a traceable deterministic workflow, authentication, review/audit controls, candidate deletion, and a connected recruiter dashboard. Synthetic model-backed benchmark results are recorded, while human-labeled production evaluation and dense/hybrid injection sensitivity remain outstanding.")

    # Ensure all existing runs, including table cells, use the requested font/color.
    for paragraph in doc.paragraphs:
        for run in paragraph.runs:
            if run.font.name is None:
                style_run(run)
    return doc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        raise SystemExit(f"Refusing to overwrite existing report: {output}")
    build_report().save(output)
    print(output)
