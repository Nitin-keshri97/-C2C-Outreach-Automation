"""Resume reading, Groq-assisted customization, and outreach drafting."""

import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CustomizationResult:
    summary: str
    relevant_experience: str
    outreach_email: str
    output_docx: Path
    output_pdf: Path | None
    used_fallback: bool
    message: str = ""


def read_resume(path: str | Path) -> str:
    """Extract text from a DOCX or PDF resume."""
    source = Path(path)
    if source.suffix.lower() == ".docx":
        try:
            from docx import Document
        except ImportError as error:
            raise RuntimeError("python-docx is required to read DOCX resumes") from error
        document = Document(source)
        return "\n".join(paragraph.text for paragraph in document.paragraphs if paragraph.text.strip())
    if source.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as error:
            raise RuntimeError("pypdf is required to read PDF resumes") from error
        return "\n".join(page.extract_text() or "" for page in PdfReader(source).pages).strip()
    raise ValueError("Resume must be a .docx or .pdf file")


def _groq_client():
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return None
    try:
        from groq import Groq
    except ImportError as error:
        raise RuntimeError("Install the groq package to use AI customization") from error
    return Groq(api_key=api_key)


def _fallback_content(resume_text: str, job_description: str, candidate_name: str) -> tuple[str, str, str]:
    """Create a clearly labeled, source-only fallback without adding claims."""
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", resume_text) if part.strip()]
    summary = "TEMPLATE FALLBACK: " + " ".join(sentences[:2])
    terms = {term.lower() for term in re.findall(r"[A-Za-z][A-Za-z+#.-]{2,}", job_description)}
    matches = [line.strip() for line in resume_text.splitlines() if any(term in line.lower() for term in terms)]
    experience = "TEMPLATE FALLBACK: " + ("\n".join(matches[:8]) if matches else "Review the source resume for relevant experience.")
    email = (
        f"Subject: {candidate_name} - potential fit for your opening\n\n"
        f"Hi,\n\nI’m reaching out regarding the role. {candidate_name}’s resume is attached for your review. "
        "Please let me know if this profile is relevant for your C2C opening.\n\nRegards"
    )
    return summary, experience, email


def _ai_content(client, resume_text: str, job_description: str, candidate_name: str, model: str) -> tuple[str, str, str]:
    prompt = f"""You are editing a resume using only the source text below.
Never invent or infer skills, qualifications, employers, dates, metrics, or experience.
Return valid JSON with exactly these string keys: summary, relevant_experience, outreach_email.
The outreach_email must include a subject line and a short professional body.

Candidate: {candidate_name}
Job description:
{job_description}

Source resume:
{resume_text}
"""
    response = client.chat.completions.create(
        model=model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": prompt}],
    )
    content = response.choices[0].message.content
    data = json.loads(content)
    return data["summary"], data["relevant_experience"], data["outreach_email"]


def _write_docx(source: Path, output: Path, resume_text: str, summary: str, experience: str) -> None:
    try:
        from docx import Document
    except ImportError as error:
        raise RuntimeError("python-docx is required to generate DOCX resumes") from error
    if source.suffix.lower() == ".docx":
        shutil.copy2(source, output)
        document = Document(output)
    else:
        document = Document()
        document.add_heading("Resume", level=1)
        document.add_paragraph(resume_text)
    document.add_page_break()
    document.add_heading("Customized Content", level=1)
    document.add_heading("Professional Summary", level=2)
    document.add_paragraph(summary)
    document.add_heading("Relevant Experience", level=2)
    document.add_paragraph(experience)
    document.save(output)


def _export_pdf(docx_path: Path, pdf_path: Path | None) -> Path | None:
    if pdf_path is None:
        return None
    try:
        from docx2pdf import convert
    except ImportError:
        return None
    try:
        convert(str(docx_path), str(pdf_path))
    except Exception:
        return None
    return pdf_path if pdf_path.exists() else None


def customize_resume(
    resume_path: str | Path,
    job_description: str,
    candidate_name: str,
    output_docx: str | Path,
    output_pdf: str | Path | None = None,
) -> CustomizationResult:
    source = Path(resume_path)
    resume_text = read_resume(source)
    summary, experience, email = _fallback_content(resume_text, job_description, candidate_name)
    used_fallback = True
    message = "TEMPLATE FALLBACK used because GROQ_API_KEY is not configured."
    try:
        client = _groq_client()
    except Exception as error:
        client = None
        message = f"TEMPLATE FALLBACK used because Groq setup failed: {error}"
    if client is not None:
        try:
            summary, experience, email = _ai_content(
                client, resume_text, job_description, candidate_name, os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
            )
            used_fallback = False
            message = "Groq customization completed."
        except Exception as error:
            message = f"TEMPLATE FALLBACK used because Groq customization failed: {error}"

    docx_output = Path(output_docx)
    docx_output.parent.mkdir(parents=True, exist_ok=True)
    _write_docx(source, docx_output, resume_text, summary, experience)
    pdf_output = _export_pdf(docx_output, Path(output_pdf) if output_pdf else None)
    if output_pdf and pdf_output is None:
        message += " PDF export unavailable; DOCX was generated."
    return CustomizationResult(summary, experience, email, docx_output, pdf_output, used_fallback, message)

