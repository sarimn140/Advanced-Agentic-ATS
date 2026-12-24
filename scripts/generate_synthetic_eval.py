"""Generate transparent, deterministic synthetic ATS evaluation fixtures.

The generated judgments are rule-based demonstrations. They are not human
judgments, candidate data, or evidence of real-world ranking performance.
"""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "notebooks" / "fixtures"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

PROFILES = [
    ("python_api", "Python API Engineer", ["python", "fastapi", "sql", "git"]),
    ("data_science", "Data Scientist", ["python", "sql", "machine learning", "statistics"]),
    ("frontend", "Frontend Engineer", ["javascript", "typescript", "react", "css"]),
    ("cloud", "Cloud Engineer", ["python", "docker", "kubernetes", "aws"]),
    ("security", "Security Analyst", ["linux", "networking", "cybersecurity", "python"]),
    ("java_api", "Java API Engineer", ["java", "sql", "git", "docker"]),
    ("ml_engineer", "Machine Learning Engineer", ["python", "pytorch", "machine learning", "sql"]),
    ("database", "Database Administrator", ["sql", "mysql", "postgresql", "linux"]),
    ("product", "Technical Product Manager", ["project management", "communication", "leadership", "data analysis"]),
    ("devops", "DevOps Engineer", ["linux", "docker", "kubernetes", "aws"]),
    ("web", "Web Developer", ["html", "css", "javascript", "react"]),
    ("analyst", "Data Analyst", ["sql", "python", "excel", "data analysis"]),
]

VARIANTS = [
    ["documentation", "testing"],
    ["api design", "monitoring"],
    ["team collaboration", "automation"],
    ["data quality", "deployment"],
    ["performance tuning", "version control"],
    ["security review", "maintenance"],
    ["reporting", "troubleshooting"],
    ["system design", "code review"],
]


def build_fixtures():
    candidates = []
    candidate_profile = {}
    for profile_id, title, skills in PROFILES:
        for variant_index, extras in enumerate(VARIANTS):
            candidate_id = f"synthetic-{profile_id}-{variant_index + 1:02d}"
            all_skills = skills + extras
            text = (
                f"{title}. Synthetic profile {profile_id} variant {variant_index + 1}. "
                f"Skills: {', '.join(all_skills)}. "
                f"Projects include {skills[0]} implementation, testing, and documentation."
            )
            candidates.append({"id": candidate_id, "text": text})
            candidate_profile[candidate_id] = skills

    queries = []
    group_labels = {}
    for query_index, (profile_id, title, skills) in enumerate(PROFILES):
        query_id = f"synthetic-query-{query_index + 1:02d}"
        relevant = {}
        for candidate in candidates:
            candidate_id = candidate["id"]
            overlap = len(set(skills) & set(candidate_profile[candidate_id])) / len(skills)
            grade = 2 if overlap >= 0.75 else 1 if overlap >= 0.5 else 0
            relevant[candidate_id] = grade
        queries.append({
            "id": query_id,
            "text": f"{title}. Required skills: {', '.join(skills)}.",
            "candidates": [dict(candidate) for candidate in candidates],
            "relevant": relevant,
        })

    for index, candidate in enumerate(candidates):
        group_labels[candidate["id"]] = "synthetic_group_a" if index % 2 == 0 else "synthetic_group_b"

    (OUTPUT_DIR / "synthetic_eval.json").write_text(
        json.dumps(queries, indent=2) + "\n", encoding="utf-8"
    )
    (OUTPUT_DIR / "synthetic_eval_groups.json").write_text(
        json.dumps(group_labels, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"Wrote {len(queries)} queries x {len(candidates)} synthetic candidates")


if __name__ == "__main__":
    build_fixtures()
