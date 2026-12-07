"""Simple end-to-end orchestration for candidate-to-recruiter outreach."""

import csv
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from analytics import generate_report
from client_config import CANDIDATES, CandidateProfile
from gmail_sender import send_outreach
from resume_customizer import CustomizationResult, customize_resume


BASE_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class PipelineResult:
    status: str
    message: str
    email_result: dict[str, str] | None = None
    resume_path: Path | None = None
    report_path: Path | None = None


def load_eligible_jobs(recruiters_path: str | Path = BASE_DIR / "recruiters.csv") -> list[dict[str, str]]:
    """Load the already-filtered recruiter records produced by Phase 1/2."""
    path = Path(recruiters_path)
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as file:
        jobs = list(csv.DictReader(file))
    for job in jobs:
        if not job.get("description"):
            job["description"] = (
                f"{job.get('title', 'Role')} at {job.get('company', 'the company')} in "
                f"{job.get('location', 'the USA')}. Contract type: {job.get('contract_type', 'C2C')}."
            )
    return [job for job in jobs if job.get("recruiter_email") and job.get("title")]


def _draft_parts(draft: str, fallback_subject: str) -> tuple[str, str]:
    lines = draft.strip().splitlines()
    subject = next((line.split(":", 1)[1].strip() for line in lines if line.lower().startswith("subject:")), fallback_subject)
    body_start = next((index + 1 for index, line in enumerate(lines) if line.lower().startswith("subject:")), 0)
    body = "\n".join(lines[body_start:]).strip() or draft.strip()
    return subject, body


def _safe_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._") or "candidate"


def run_pipeline(
    candidate: CandidateProfile,
    resume_path: str | Path,
    job: dict[str, str],
    history_path: str | Path = BASE_DIR / "email_sent_history.csv",
    output_dir: str | Path = BASE_DIR,
    test_mode: bool = True,
    test_recipient: str | None = None,
    confirm: Callable[[object], bool] | None = None,
    customizer: Callable[..., CustomizationResult] = customize_resume,
    sender: Callable[..., dict[str, str]] = send_outreach,
    report_generator: Callable[..., Path] = generate_report,
) -> PipelineResult:
    """Customize, preview, send, and report for one selected candidate and job."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    try:
        resume_output = output / f"customized_resume_{_safe_filename(candidate.name)}.docx"
        customization = customizer(
            resume_path,
            job.get("description", ""),
            candidate.name,
            resume_output,
        )
        subject, body = _draft_parts(customization.outreach_email, f"{candidate.name} - {job.get('title', 'opportunity')}")
        delivery_recipient = test_recipient or os.getenv("GMAIL_TEST_RECIPIENT") if test_mode else job["recruiter_email"]
        print("\nComplete email preview")
        print(f"To: {delivery_recipient or '[GMAIL_TEST_RECIPIENT required]'}")
        print(f"Recruiter: {job['recruiter_email']}")
        print(f"Subject: {subject}\n\n{body}")
        print(f"Attachment: {customization.output_docx}")
        email_result = sender(
            candidate.email,
            job["recruiter_email"],
            subject,
            body,
            customization.output_docx,
            history_path,
            test_mode=test_mode,
            test_recipient=test_recipient,
            confirm=confirm,
            show_preview=False,
        )
        report_path = report_generator(output / "analytics_report.html", BASE_DIR / "recruiters.csv", history_path, BASE_DIR / "sample_jobs.csv")
        status = email_result.get("status", "unknown")
        detail = f" ({email_result.get('error', 'no additional error details')})" if status == "failed" else ""
        return PipelineResult(status, f"Pipeline completed with status: {status}{detail}", email_result, customization.output_docx, report_path)
    except (OSError, KeyError, RuntimeError, ValueError) as error:
        return PipelineResult("error", f"Pipeline failed safely: {error}")


def run_pipeline_cli(
    history_path: str | Path = BASE_DIR / "email_sent_history.csv",
    recruiters_path: str | Path = BASE_DIR / "recruiters.csv",
) -> PipelineResult | None:
    """Interactive selection wrapper used by the main CLI."""
    print("\nAvailable candidates")
    for index, candidate in enumerate(CANDIDATES, start=1):
        print(f"{index}. {candidate.name} ({candidate.email})")
    try:
        candidate_index = int(input("Select candidate number: ").strip()) - 1
        candidate = CANDIDATES[candidate_index]
        resume_path = input("Resume path (.docx or .pdf): ").strip()
        jobs = load_eligible_jobs(recruiters_path)
        if not jobs:
            print("No eligible jobs are available in recruiters.csv.")
            return PipelineResult("error", "No eligible jobs are available.")
        print("\nAvailable eligible jobs")
        for index, job in enumerate(jobs, start=1):
            print(f"{index}. {job['title']} | {job.get('company', '')} | {job['location']} | {job['recruiter_email']}")
        job = jobs[int(input("Select job number: ").strip()) - 1]
        test_mode = input("Use test recipient mode? [Y/n]: ").strip().lower() != "n"
        test_recipient = input("Authorized test recipient (optional if configured): ").strip() or None
        result = run_pipeline(candidate, resume_path, job, history_path=history_path, test_mode=test_mode, test_recipient=test_recipient, confirm=lambda _: input("Approve this send? type YES: ").strip() == "YES")
        print(result.message)
        return result
    except (ValueError, IndexError, OSError) as error:
        print(f"Pipeline input failed safely: {error}")
        return PipelineResult("error", f"Pipeline input failed safely: {error}")

