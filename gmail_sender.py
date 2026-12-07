"""Small Gmail SMTP sender with preview, confirmation, test mode, and history."""

import csv
import mimetypes
import os
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path
from typing import Callable

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

if load_dotenv:
    load_dotenv(Path(__file__).resolve().parent / ".env", override=False)


HISTORY_FIELDS = [
    "candidate_email", "recruiter_email", "timestamp", "subject", "message_id", "status",
    "reply_status", "reply_timestamp", "followup_sent", "followup_message_id",
    "followup_timestamp", "followup_status",
]


def attachment_info(attachment: str | Path) -> dict[str, object]:
    path = Path(attachment)
    if not path.exists():
        raise FileNotFoundError(f"Attachment does not exist: {path.name}")
    if not path.is_file():
        raise ValueError(f"Attachment is not a file: {path.name}")
    size = path.stat().st_size
    if size <= 0:
        raise ValueError(f"Attachment is empty: {path.name}")
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return {"path": path, "size": size, "mime_type": content_type}


def build_email(
    candidate_email: str,
    recruiter_email: str,
    subject: str,
    body: str,
    attachment: str | Path | None = None,
    in_reply_to: str | None = None,
    references: str | None = None,
) -> EmailMessage:
    message = EmailMessage()
    message["From"] = candidate_email
    message["To"] = recruiter_email
    message["Subject"] = subject
    message["Message-ID"] = make_msgid()
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
    if references:
        message["References"] = references
    message.set_content(body)
    if attachment:
        info = attachment_info(attachment)
        path = info["path"]
        content_type = info["mime_type"]
        maintype, subtype = (content_type or "application/octet-stream").split("/", 1)
        message.add_attachment(path.read_bytes(), maintype=maintype, subtype=subtype, filename=path.name)
    return message


def load_history(history_path: str | Path) -> list[dict[str, str]]:
    path = Path(history_path)
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as file:
        return [{field: row.get(field, "") for field in HISTORY_FIELDS} for row in csv.DictReader(file)]


def write_history(history_path: str | Path, rows: list[dict[str, str]]) -> None:
    path = Path(history_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=HISTORY_FIELDS)
        writer.writeheader()
        writer.writerows({field: row.get(field, "") for field in HISTORY_FIELDS} for row in rows)


def update_history_row(history_path: str | Path, predicate, updates: dict[str, str]) -> bool:
    rows = load_history(history_path)
    changed = False
    for row in rows:
        if predicate(row):
            row.update(updates)
            changed = True
    if changed:
        write_history(history_path, rows)
    return changed


def _already_sent(candidate_email: str, recruiter_email: str, history_path: Path) -> bool:
    return any(
        row.get("candidate_email", "").lower() == candidate_email.lower()
        and row.get("recruiter_email", "").lower() == recruiter_email.lower()
        and row.get("status") == "sent"
        for row in load_history(history_path)
    )


def _record(history_path: Path, row: dict[str, str]) -> None:
    rows = load_history(history_path)
    rows.append(row)
    write_history(history_path, rows)


def send_outreach(
    candidate_email: str,
    recruiter_email: str,
    subject: str,
    body: str,
    attachment: str | Path | None = None,
    history_path: str | Path = "email_sent_history.csv",
    test_mode: bool = True,
    test_recipient: str | None = None,
    confirm: Callable[[EmailMessage], bool] | None = None,
    smtp_factory=smtplib.SMTP,
    show_preview: bool = True,
) -> dict[str, str]:
    """Send one message, recording only an actual successful SMTP send as sent."""
    history = Path(history_path)
    if _already_sent(candidate_email, recruiter_email, history):
        return {"status": "duplicate", "message_id": ""}
    recipient = (test_recipient or os.getenv("GMAIL_TEST_RECIPIENT")) if test_mode else recruiter_email
    if not recipient:
        return {"status": "failed", "message_id": "", "error": "Test recipient is required in test mode"}
    sender_email = os.getenv("GMAIL_ADDRESS") or candidate_email
    try:
        message = build_email(sender_email, recipient, subject, body, attachment)
    except Exception as error:
        error_type = type(error).__name__
        return {"status": "failed", "message_id": "", "error_type": error_type, "error": f"{error_type}: {error}"}
    if show_preview:
        print(f"\nEmail preview\nTo: {recipient}\nSubject: {subject}\n\n{body}")
    if confirm is None or not confirm(message):
        _record(history, {"candidate_email": candidate_email, "recruiter_email": recruiter_email, "timestamp": "", "subject": subject, "message_id": "", "status": "simulated"})
        return {"status": "simulated", "message_id": ""}
    try:
        context = ssl.create_default_context()
        with smtp_factory(os.getenv("GMAIL_SMTP_HOST", "smtp.gmail.com"), int(os.getenv("GMAIL_SMTP_PORT", "587"))) as smtp:
            smtp.starttls(context=context)
            smtp.login(sender_email, os.environ["GMAIL_APP_PASSWORD"])
            smtp.send_message(message)
        message_id = message["Message-ID"] or ""
        # Keep candidate identity in history separate from the SMTP login identity.
        _record(history, {"candidate_email": candidate_email, "recruiter_email": recruiter_email, "timestamp": datetime.now(timezone.utc).isoformat(), "subject": subject, "message_id": message_id, "status": "sent", "reply_status": "unanswered", "followup_sent": "no"})
        return {"status": "sent", "message_id": message_id}
    except Exception as error:
        error_type = type(error).__name__
        safe_error = str(error).replace(os.getenv("GMAIL_APP_PASSWORD", ""), "[REDACTED]") if os.getenv("GMAIL_APP_PASSWORD") else str(error)
        _record(history, {"candidate_email": candidate_email, "recruiter_email": recruiter_email, "timestamp": datetime.now(timezone.utc).isoformat(), "subject": subject, "message_id": "", "status": "failed"})
        return {"status": "failed", "message_id": "", "error_type": error_type, "error": f"{error_type}: {safe_error}"}

