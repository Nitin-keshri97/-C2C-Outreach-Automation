"""Find and send one approved, threaded follow-up per original outreach."""

import os
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from gmail_sender import build_email, load_history, update_history_row
from resume_customizer import _groq_client


def _parse_timestamp(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return None
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def find_due_followups(history_path: str | Path, now: datetime | None = None, minimum_days: int = 7) -> list[dict[str, str]]:
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    due: list[dict[str, str]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for row in load_history(history_path):
        pair = (row.get("candidate_email", "").lower(), row.get("recruiter_email", "").lower())
        sent_at = _parse_timestamp(row.get("timestamp", ""))
        if (
            row.get("status") == "sent"
            and sent_at is not None
            and sent_at <= current - timedelta(days=minimum_days)
            and row.get("reply_status") != "replied"
            and row.get("followup_sent") != "yes"
            and row.get("message_id")
            and pair not in seen_pairs
        ):
            due.append(row)
            seen_pairs.add(pair)
    return due


def generate_followup(row: dict[str, str], job_description: str = "") -> tuple[str, bool]:
    fallback = (
        f"Subject: Re: {row.get('subject', 'your opening')}\n\n"
        f"Hi,\n\nI wanted to follow up on {row.get('candidate_email', 'the candidate')}'s profile for your opening. "
        "Please let me know if the opportunity is still active or if you need any additional information.\n\nRegards"
    )
    try:
        client = _groq_client()
        if client is None:
            return fallback, True
        prompt = (
            "Write a short follow-up email using only these facts. Never invent skills, qualifications, dates, or experience. "
            "Return plain text with a Subject line and body.\n"
            f"Candidate email: {row.get('candidate_email', '')}\nOriginal subject: {row.get('subject', '')}\n"
            f"Job description: {job_description}\n"
        )
        response = client.chat.completions.create(
            model=os.getenv("GROQ_MODEL", "llama-3.1-8b-instant"),
            temperature=0,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content, False
    except Exception:
        return fallback, True


def send_followups(
    history_path: str | Path = "email_sent_history.csv",
    now: datetime | None = None,
    test_mode: bool = True,
    test_recipient: str | None = None,
    confirm: Callable[[object], bool] | None = None,
    smtp_factory=smtplib.SMTP,
) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for row in find_due_followups(history_path, now):
        body, used_fallback = generate_followup(row)
        subject = next((line[9:].strip() for line in body.splitlines() if line.lower().startswith("subject:")), f"Re: {row['subject']}")
        recipient = (test_recipient or os.getenv("GMAIL_TEST_RECIPIENT")) if test_mode else row["recruiter_email"]
        if not recipient:
            results.append({"status": "failed", "message_id": "", "error": "Test recipient is required in test mode"})
            continue
        references = " ".join(value for value in (row.get("message_id"), row.get("followup_message_id")) if value)
        message = build_email(row["candidate_email"], recipient, subject, body, in_reply_to=row["message_id"], references=references)
        print(f"\nFollow-up preview\nTo: {recipient}\nSubject: {subject}\n\n{body}")
        if confirm is None or not confirm(message):
            results.append({"status": "simulated", "message_id": "", "fallback": str(used_fallback)})
            continue
        try:
            with smtp_factory(os.getenv("GMAIL_SMTP_HOST", "smtp.gmail.com"), int(os.getenv("GMAIL_SMTP_PORT", "587"))) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                smtp.login(row["candidate_email"], os.environ["GMAIL_APP_PASSWORD"])
                smtp.send_message(message)
            message_id = message["Message-ID"] or ""
            update_history_row(history_path, lambda item, original=row: item.get("message_id") == original.get("message_id"), {
                "followup_sent": "yes", "followup_message_id": message_id,
                "followup_timestamp": datetime.now(timezone.utc).isoformat(), "followup_status": "sent",
            })
            results.append({"status": "sent", "message_id": message_id, "fallback": str(used_fallback)})
        except Exception as error:
            update_history_row(history_path, lambda item, original=row: item.get("message_id") == original.get("message_id"), {"followup_status": "failed"})
            results.append({"status": "failed", "message_id": "", "error": str(error)})
    return results

