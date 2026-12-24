
import io
import re
import shutil
from pathlib import Path

import pymupdf
import pytesseract
from docx import Document
from PIL import Image


# Configure Tesseract automatically on Windows if it is not in PATH.
TESSERACT_EXE = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")

if not shutil.which("tesseract") and TESSERACT_EXE.exists():
    pytesseract.pytesseract.tesseract_cmd = str(TESSERACT_EXE)


EMAIL_PATTERN = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)


def _clean_text(text: str) -> str:
    """Normalize extracted text without destroying line structure."""
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _detect_name(text: str) -> str | None:
    """
    Heuristic name detection from the first few non-empty lines.
    This is not identity verification.
    """
    ignored = {
        "resume",
        "curriculum vitae",
        "cv",
        "profile",
        "contact",
        "contact information",
        "personal details",
    }

    for line in text.splitlines()[:10]:
        candidate = line.strip()
        candidate = re.sub(r"\s+", " ", candidate)

        if not candidate or len(candidate) > 70:
            continue

        if candidate.lower() in ignored:
            continue

        if EMAIL_PATTERN.search(candidate):
            continue

        if re.search(r"\d", candidate):
            continue

        words = candidate.split()

        if 2 <= len(words) <= 4 and all(
            re.fullmatch(r"[A-Za-z][A-Za-z'.-]*", word)
            for word in words
        ):
            return candidate

    return None


def _ocr_page(page) -> tuple[str, float]:
    """Run OCR on one PDF page and return text and confidence."""
    if not shutil.which("tesseract") and not TESSERACT_EXE.exists():
        raise RuntimeError(
            "Tesseract OCR executable was not found. "
            "Install Tesseract or configure its executable path."
        )

    pixmap = page.get_pixmap(
        matrix=pymupdf.Matrix(2, 2),
        colorspace=pymupdf.csRGB,
        alpha=False,
    )

    image = Image.open(io.BytesIO(pixmap.tobytes("png")))

    text = pytesseract.image_to_string(
        image,
        lang="eng",
        config="--psm 3",
    )

    data = pytesseract.image_to_data(
        image,
        lang="eng",
        config="--psm 3",
        output_type=pytesseract.Output.DICT,
    )

    valid_scores = []

    for value in data["conf"]:
        try:
            score = float(value)
            if score >= 0:
                valid_scores.append(score)
        except (TypeError, ValueError):
            continue

    confidence = (
        sum(valid_scores) / len(valid_scores) / 100
        if valid_scores
        else 0.0
    )

    return _clean_text(text), round(confidence, 4)


def _extract_pdf(file_bytes: bytes) -> list[dict]:
    """Extract text page by page, using OCR when needed."""
    pages = []

    try:
        document = pymupdf.open(
            stream=file_bytes,
            filetype="pdf",
        )

        if document.is_encrypted:
            raise ValueError("Password-protected PDFs are not supported.")

        for index, page in enumerate(document):
            text = _clean_text(page.get_text("text"))

            # Short or empty native text usually indicates a scanned page.
            if len(text) < 40:
                ocr_text, ocr_confidence = _ocr_page(page)

                if len(ocr_text) > len(text):
                    text = ocr_text
                    source_method = "tesseract_ocr"
                    confidence = ocr_confidence
                else:
                    source_method = "pymupdf"
                    confidence = 0.95 if text else 0.0
            else:
                source_method = "pymupdf"
                confidence = 0.95

            pages.append(
                {
                    "page_number": index + 1,
                    "content": text,
                    "source_method": source_method,
                    "confidence": round(confidence, 4),
                }
            )

        document.close()

    except (ValueError, RuntimeError):
        raise
    except Exception as exc:
        raise ValueError(f"Could not parse PDF: {exc}") from exc

    return pages


def _extract_docx(file_bytes: bytes) -> list[dict]:
    """Extract DOCX paragraphs and tables."""
    try:
        document = Document(io.BytesIO(file_bytes))

        parts = []

        for paragraph in document.paragraphs:
            text = paragraph.text.strip()
            if text:
                parts.append(text)

        for table in document.tables:
            for row in table.rows:
                cells = [
                    cell.text.strip().replace("\n", " ")
                    for cell in row.cells
                ]

                row_text = " | ".join(
                    cell for cell in cells if cell
                )

                if row_text:
                    parts.append(row_text)

        text = _clean_text("\n".join(parts))

        return [
            {
                "page_number": None,
                "content": text,
                "source_method": "python_docx",
                "confidence": 0.95 if text else 0.0,
            }
        ]

    except Exception as exc:
        raise ValueError(f"Could not parse DOCX: {exc}") from exc


def extract_resume(file_bytes: bytes, extension: str) -> dict:
    """
    Public parser entry point.

    Returns extracted text, basic candidate metadata,
    overall heuristic confidence and page-level provenance.
    """
    if not file_bytes:
        raise ValueError("Resume file is empty.")

    extension = extension.lower().strip()

    if not extension.startswith("."):
        extension = f".{extension}"

    if extension == ".pdf":
        pages = _extract_pdf(file_bytes)
    elif extension == ".docx":
        pages = _extract_docx(file_bytes)
    else:
        raise ValueError("Only PDF and DOCX files are supported.")

    full_text = _clean_text(
        "\n\n".join(
            page["content"]
            for page in pages
            if page["content"]
        )
    )

    email_match = EMAIL_PATTERN.search(full_text)

    total_characters = sum(
        len(page["content"])
        for page in pages
    )

    if total_characters:
        confidence = sum(
            len(page["content"]) * page["confidence"]
            for page in pages
        ) / total_characters
    else:
        confidence = 0.0

    return {
        "text": full_text,
        "candidate_name": _detect_name(full_text),
        "candidate_email": (
            email_match.group(0).lower()
            if email_match
            else None
        ),
        "confidence": round(confidence, 4),
        "pages": pages,
    }
