import re


SKILL_VOCABULARY = [
    "machine learning",
    "deep learning",
    "natural language processing",
    "computer vision",
    "artificial intelligence",
    "data analysis",
    "data science",
    "project management",
    "problem solving",
    "communication",
    "teamwork",
    "leadership",
    "fastapi",
    "django",
    "flask",
    "react",
    "angular",
    "node.js",
    "javascript",
    "typescript",
    "python",
    "java",
    "c++",
    "c#",
    "sql",
    "mysql",
    "postgresql",
    "mongodb",
    "sqlite",
    "html",
    "css",
    "git",
    "github",
    "docker",
    "kubernetes",
    "aws",
    "azure",
    "linux",
    "excel",
    "power bi",
    "tableau",
    "tensorflow",
    "pytorch",
    "scikit-learn",
    "rest api",
    "api development",
    "software development",
    "cybersecurity",
    "networking",
]


PREFERRED_MARKERS = (
    "preferred",
    "nice to have",
    "bonus",
    "plus point",
    "desirable",
    "optional",
)


def _find_skills(text: str) -> list[str]:
    normalized = text.lower()
    found = []

    for skill in sorted(SKILL_VOCABULARY, key=len, reverse=True):
        pattern = (
            r"(?<![a-z0-9+#])"
            + re.escape(skill)
            + r"(?![a-z0-9+#])"
        )

        if re.search(pattern, normalized):
            found.append(skill)

    return sorted(set(found))


def _extract_title(lines: list[str]) -> str:
    for line in lines:
        cleaned = line.strip().lstrip("#").strip()

        if not cleaned:
            continue

        cleaned = re.sub(
            r"^(job title|position)\s*:\s*",
            "",
            cleaned,
            flags=re.IGNORECASE,
        )

        if len(cleaned) <= 150:
            return cleaned[:200]

    return "Untitled Position"


def _extract_experience(text: str):
    normalized = text.lower()

    range_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:-|to)\s*"
        r"(\d+(?:\.\d+)?)\s*\+?\s*years?",
        normalized,
    )

    if range_match:
        return (
            float(range_match.group(1)),
            float(range_match.group(2)),
        )

    minimum_match = re.search(
        r"(?:at least|minimum(?:\s+of)?|min\.?)\s*"
        r"(\d+(?:\.\d+)?)\s*\+?\s*years?",
        normalized,
    )

    if minimum_match:
        return float(minimum_match.group(1)), None

    plus_match = re.search(
        r"(\d+(?:\.\d+)?)\s*\+\s*years?",
        normalized,
    )

    if plus_match:
        return float(plus_match.group(1)), None

    return None, None


def _extract_education(text: str) -> list[str]:
    patterns = [
        r"bachelor(?:'s)?(?:\s+degree)?"
        r"(?:\s+in\s+[a-zA-Z ]+)?",
        r"master(?:'s)?(?:\s+degree)?"
        r"(?:\s+in\s+[a-zA-Z ]+)?",
        r"ph\.?d\.?(?:\s+in\s+[a-zA-Z ]+)?",
        r"b\.?s\.?(?:\s+in\s+[a-zA-Z ]+)?",
        r"m\.?s\.?(?:\s+in\s+[a-zA-Z ]+)?",
        r"b\.?s\.?c\.?(?:\s+in\s+[a-zA-Z ]+)?",
        r"m\.?s\.?c\.?(?:\s+in\s+[a-zA-Z ]+)?",
    ]

    found = []

    for pattern in patterns:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            value = re.sub(r"\s+", " ", match.group(0)).strip()

            if value and value.lower() not in {
                item.lower() for item in found
            }:
                found.append(value)

    return found


def _extract_responsibilities(lines: list[str]) -> list[str]:
    responsibilities = []

    for line in lines:
        cleaned = line.strip()

        if re.match(r"^[-*•]\s+", cleaned):
            item = re.sub(r"^[-*•]\s+", "", cleaned).strip()

            if len(item) >= 8:
                responsibilities.append(item)

    return responsibilities


def _extract_preferred_text(lines: list[str]) -> str:
    """Collect skills under a preferred heading, including following bullets."""
    preferred_lines = []
    in_preferred_section = False

    for line in lines:
        normalized = line.lower().strip().rstrip(":")
        heading = normalized.strip("# -*â€¢ ")

        if any(marker in normalized for marker in PREFERRED_MARKERS):
            in_preferred_section = True
            preferred_lines.append(line)
            continue

        if re.match(r"^(required|requirements|qualifications|responsibilities)\b", heading):
            in_preferred_section = False

        if in_preferred_section:
            preferred_lines.append(line)

    return "\n".join(preferred_lines)


def extract_job_description(description: str) -> dict:
    if not description or not description.strip():
        raise ValueError("Job description cannot be empty.")

    lines = [
        line.strip()
        for line in description.splitlines()
        if line.strip()
    ]

    title = _extract_title(lines)

    preferred_text = _extract_preferred_text(lines)

    preferred_skills = _find_skills(preferred_text)
    all_skills = _find_skills(description)

    required_skills = [
        skill
        for skill in all_skills
        if skill not in preferred_skills
    ]

    min_experience, max_experience = _extract_experience(description)

    education = _extract_education(description)
    responsibilities = _extract_responsibilities(lines)

    return {
        "title": title,
        "required_skills": required_skills,
        "preferred_skills": preferred_skills,
        "min_experience_years": min_experience,
        "max_experience_years": max_experience,
        "education_requirements": education,
        "responsibilities": responsibilities,
        "extraction_method": "rule_based_heuristic",
    }
