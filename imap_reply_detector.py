"""Securely inspect Gmail headers and mark matching outreach rows as replied."""

import email
import imaplib
import os
import socket
from datetime import datetime, timedelta, timezone
from email.utils import parseaddr
from pathlib import Path
from typing import Callable

from gmail_sender import load_history, write_history


def _int_env(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        return max(minimum, min(maximum, int(os.getenv(name, str(default)))))
    except ValueError:
        return default


def _connect(imap_factory, host: str, port: int, timeout: int):
    """Connect with a bounded timeout while remaining friendly to test fakes."""
    try:
        return imap_factory(host, port, timeout=timeout)
    except TypeError:
        return imap_factory(host, port)


def scan_replies(
    history_path: str | Path = "email_sent_history.csv",
    imap_factory=imaplib.IMAP4_SSL,
    progress: Callable[[str], None] = print,
) -> dict[str, object]:
    """Scan only recent headers and return promptly on connection or socket errors."""
    rows = load_history(history_path)
    if not rows:
        return {"status": "ok", "replies_found": 0, "message": "No sent outreach history found."}
    connection = None
    replies_found = 0
    connect_timeout = _int_env("GMAIL_IMAP_CONNECT_TIMEOUT", 15, 1, 120)
    read_timeout = _int_env("GMAIL_IMAP_READ_TIMEOUT", 15, 1, 120)
    recent_days = _int_env("GMAIL_IMAP_RECENT_DAYS", 30, 1, 365)
    max_emails = _int_env("GMAIL_IMAP_MAX_EMAILS", 50, 1, 500)
    try:
        host = os.getenv("GMAIL_IMAP_HOST", "imap.gmail.com")
        port = _int_env("GMAIL_IMAP_PORT", 993, 1, 65535)
        progress(f"[IMAP] Connecting to {host}:{port} (timeout {connect_timeout}s)...")
        connection = _connect(imap_factory, host, port, connect_timeout)
        if getattr(connection, "sock", None) is not None:
            connection.sock.settimeout(read_timeout)
        progress("[IMAP] Authenticating and selecting INBOX...")
        connection.login(os.environ["GMAIL_ADDRESS"], os.environ["GMAIL_APP_PASSWORD"])
        connection.select("INBOX")
        since = (datetime.now(timezone.utc) - timedelta(days=recent_days)).strftime("%d-%b-%Y")
        progress(f"[IMAP] Searching messages since {since} (maximum {max_emails})...")
        status, data = connection.search(None, "SINCE", since)
        if status != "OK":
            message = "Gmail IMAP search failed."
            progress(f"[IMAP] {message}")
            return {"status": "error", "replies_found": 0, "message": message}
        numbers = (data[0] or b"").split()[-max_emails:]
        progress(f"[IMAP] Found {len(numbers)} recent message(s); reading headers only...")
        header_fields = "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID FROM IN-REPLY-TO REFERENCES SUBJECT DATE)])"
        for index, number in enumerate(numbers, start=1):
            if index == 1 or index % 10 == 0 or index == len(numbers):
                progress(f"[IMAP] Checking header {index}/{len(numbers)}...")
            status, message_data = connection.fetch(number, header_fields)
            if status != "OK":
                continue
            raw = b"".join(part[1] for part in message_data if isinstance(part, tuple) and len(part) > 1)
            incoming = email.message_from_bytes(raw)
            sender = parseaddr(incoming.get("From", ""))[1].lower()
            references = {value.strip() for value in (incoming.get("In-Reply-To", "").split() + incoming.get("References", "").split())}
            for row in rows:
                tracked_ids = {row.get("message_id", ""), row.get("followup_message_id", "")} - {""}
                if sender == row.get("recruiter_email", "").lower() and tracked_ids.intersection(references) and row.get("reply_status") != "replied":
                    row["reply_status"] = "replied"
                    row["reply_timestamp"] = incoming.get("Date", "")
                    replies_found += 1
        write_history(history_path, rows)
        message = f"Reply scan complete: {replies_found} reply/replies found."
        progress(f"[IMAP] {message}")
        return {"status": "ok", "replies_found": replies_found, "message": message}
    except (imaplib.IMAP4.error, TimeoutError, socket.timeout, OSError, KeyError) as error:
        message = f"Reply scan failed safely: {error}"
        progress(f"[IMAP] {message}")
        return {"status": "error", "replies_found": replies_found, "message": message}
    except Exception as error:
        message = f"Reply scan failed safely: {error}"
        progress(f"[IMAP] {message}")
        return {"status": "error", "replies_found": replies_found, "message": message}
    finally:
        if connection is not None:
            try:
                connection.logout()
            except Exception:
                pass

