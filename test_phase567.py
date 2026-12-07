import csv
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch

from analytics import generate_report
from followup_sender import send_followups
from gmail_sender import HISTORY_FIELDS, load_history, write_history
from imap_reply_detector import scan_replies


class FollowupSMTP:
    sent = []

    def __init__(self, *_args):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def starttls(self, context):
        pass

    def login(self, *_args):
        pass

    def send_message(self, message):
        self.sent.append(message)


class ReplyIMAP:
    def login(self, *_args):
        return "OK", []

    def select(self, *_args):
        return "OK", []

    def search(self, *_args):
        return "OK", [b"1"]

    def fetch(self, *_args):
        headers = (
            b"From: recruiter@example.com\r\n"
            b"In-Reply-To: <original@example.com>\r\n"
            b"References: <original@example.com>\r\n"
            b"Date: Mon, 14 Dec 2026 10:00:00 +0000\r\n\r\n"
        )
        return "OK", [(b"header", headers)]

    def logout(self):
        return "OK", []


class Phase567Tests(unittest.TestCase):
    def _history(self, path: Path):
        write_history(path, [{
            "candidate_email": "candidate@example.com",
            "recruiter_email": "recruiter@example.com",
            "timestamp": (datetime.now(timezone.utc) - timedelta(days=8)).isoformat(),
            "subject": "Python Developer",
            "message_id": "<original@example.com>",
            "status": "sent",
            "reply_status": "unanswered",
            "followup_sent": "no",
        }])

    def test_followup_is_threaded_and_recorded_after_approval(self):
        with tempfile.TemporaryDirectory() as directory:
            history = Path(directory) / "history.csv"
            self._history(history)
            with patch.dict(os.environ, {"GMAIL_APP_PASSWORD": "app-password"}, clear=False):
                results = send_followups(history, test_mode=False, confirm=lambda message: message["In-Reply-To"] == "<original@example.com>", smtp_factory=FollowupSMTP)
            self.assertEqual(results[0]["status"], "sent")
            self.assertEqual(load_history(history)[0]["followup_sent"], "yes")
            self.assertTrue(FollowupSMTP.sent[-1]["References"])

    def test_followup_requires_approval(self):
        with tempfile.TemporaryDirectory() as directory:
            history = Path(directory) / "history.csv"
            self._history(history)
            result = send_followups(history, test_mode=False, confirm=lambda _: False, smtp_factory=FollowupSMTP)
            self.assertEqual(result[0]["status"], "simulated")
            self.assertEqual(load_history(history)[0]["followup_sent"], "no")

    def test_imap_reply_updates_matching_history_row(self):
        with tempfile.TemporaryDirectory() as directory:
            history = Path(directory) / "history.csv"
            self._history(history)
            with patch.dict(os.environ, {"GMAIL_ADDRESS": "candidate@example.com", "GMAIL_APP_PASSWORD": "app-password"}, clear=False):
                result = scan_replies(history, imap_factory=lambda *_args: ReplyIMAP())
            self.assertEqual(result["replies_found"], 1)
            self.assertEqual(load_history(history)[0]["reply_status"], "replied")

    def test_analytics_report_contains_dark_dashboard_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            recruiters = root / "recruiters.csv"
            with recruiters.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=["recruiter_email"])
                writer.writeheader()
                writer.writerow({"recruiter_email": "recruiter@example.com"})
            history = root / "history.csv"
            self._history(history)
            output = generate_report(root / "analytics_report.html", recruiters, history, "sample_jobs.csv")
            content = output.read_text(encoding="utf-8")
            self.assertIn("C2C Outreach Analytics", content)
            self.assertIn("#111827", content)
            self.assertIn("Total recruiters", content)
            self.assertIn("Pending outreach", content)


if __name__ == "__main__":
    unittest.main()

