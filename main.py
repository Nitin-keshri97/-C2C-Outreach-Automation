"""Interactive CLI for the C2C recruitment and outreach preparation system."""

from pathlib import Path
import os

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

from client_config import TARGET_JOB_ROLES
from analytics import generate_report
from followup_sender import send_followups
from gmail_sender import send_outreach
from imap_reply_detector import scan_replies
from pipeline import run_pipeline_cli
from job_import import (
    import_jobs_from_csv,
    is_eligible_job,
    parse_manual_job,
    save_eligible_jobs,
)
from resume_customizer import customize_resume


BASE_DIR = Path(__file__).parent
RECRUITERS_FILE = BASE_DIR / "recruiters.csv"
HISTORY_FILE = BASE_DIR / "email_sent_history.csv"
ANALYTICS_FILE = BASE_DIR / "analytics_report.html"

if load_dotenv:
    load_dotenv(BASE_DIR / ".env")


def process_jobs(jobs: list[dict[str, str]]) -> int:
    eligible = [job for job in jobs if is_eligible_job(job, TARGET_JOB_ROLES)]
    total = save_eligible_jobs(eligible, RECRUITERS_FILE)
    print(f"Eligible jobs: {len(eligible)} | Unique recruiters stored: {total}")
    return len(eligible)


def main() -> None:
    while True:
        print("\nC2C Recruitment and Outreach Automation")
        print("1. Import jobs from CSV")
        print("2. Add one job manually")
        print("3. Show target roles")
        print("4. Customize a resume and draft outreach")
        print("5. Send a test outreach email")
        print("6. Scan Gmail replies")
        print("7. Send due follow-ups")
        print("8. Generate analytics report")
        print("9. Exit")
        print("10. Run Complete Outreach Pipeline")
        choice = input("Choose an option: ").strip()

        if choice == "1":
            path = input("CSV path [sample_jobs.csv]: ").strip() or str(BASE_DIR / "sample_jobs.csv")
            try:
                process_jobs(import_jobs_from_csv(path))
            except (OSError, ValueError) as error:
                print(f"Could not import jobs: {error}")
        elif choice == "2":
            print("Enter key: value lines (blank line to finish):")
            lines: list[str] = []
            while True:
                line = input()
                if not line:
                    break
                lines.append(line)
            process_jobs([parse_manual_job("\n".join(lines))])
        elif choice == "3":
            print("Target roles: " + ", ".join(TARGET_JOB_ROLES))
        elif choice == "4":
            try:
                resume = input("Resume path (.docx or .pdf): ").strip()
                job_description = input("Job description: ").strip()
                candidate_name = input("Candidate name: ").strip()
                result = customize_resume(resume, job_description, candidate_name, BASE_DIR / "customized_resume.docx", BASE_DIR / "customized_resume.pdf")
                print(result.message)
                print(f"DOCX: {result.output_docx}")
                print(f"Draft email:\n{result.outreach_email}")
            except (OSError, RuntimeError, ValueError) as error:
                print(f"Could not customize resume: {error}")
        elif choice == "5":
            candidate_email = input("Candidate Gmail address: ").strip() or os.getenv("GMAIL_ADDRESS", "")
            recruiter_email = input("Recruiter email: ").strip()
            subject = input("Subject: ").strip()
            body = input("Email body: ").strip()
            attachment = input("Attachment path (optional): ").strip() or None
            result = send_outreach(candidate_email, recruiter_email, subject, body, attachment, HISTORY_FILE, test_mode=True, confirm=lambda _: input("Confirm send? type YES: ").strip() == "YES")
            print(f"Email status: {result['status']}")
        elif choice == "6":
            result = scan_replies(HISTORY_FILE)
            print(result["message"])
        elif choice == "7":
            test_mode = input("Use test mode? [Y/n]: ").strip().lower() != "n"
            results = send_followups(
                HISTORY_FILE,
                test_mode=test_mode,
                confirm=lambda _: input("Confirm this follow-up? type YES: ").strip() == "YES",
            )
            print("Follow-up results: " + ", ".join(result["status"] for result in results) if results else "No follow-ups are due.")
        elif choice == "8":
            report = generate_report(ANALYTICS_FILE, RECRUITERS_FILE, HISTORY_FILE, BASE_DIR / "sample_jobs.csv")
            print(f"Analytics report written to {report}")
        elif choice == "9":
            print("Goodbye.")
            return
        elif choice == "10":
            run_pipeline_cli(HISTORY_FILE, RECRUITERS_FILE)
        else:
            print("Please choose an available menu option.")


if __name__ == "__main__":
    main()

