import csv
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from docx import Document

from gmail_sender import send_outreach
from resume_customizer import customize_resume, read_resume


class FakeSMTP:
    sent_messages = []
    last_login = None

    def __init__(self, host, port):
        self.host = host
        self.port = port

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def starttls(self, context=None):
        self.context = context

    def login(self, email, password):
        type(self).last_login = (email, password)

    def send_message(self, message):
        self.sent_messages.append(message)


class Phase34Tests(unittest.TestCase):
    def test_groq_customization_uses_mocked_response_and_creates_docx(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "resume.docx"
            Document().save(source)
            response = SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='{"summary":"Verified summary","relevant_experience":"Verified experience","outreach_email":"Subject: Hello\\n\\nHi"}'))]
            )
            client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_: response)))
            with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}), patch("resume_customizer._groq_client", return_value=client):
                result = customize_resume(source, "Python role", "Alex", root / "custom.docx")
            self.assertFalse(result.used_fallback)
            self.assertEqual(result.summary, "Verified summary")
            self.assertTrue(result.output_docx.exists())

    def test_fallback_is_labeled_and_resume_text_is_read(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "resume.docx"
            document = Document()
            document.add_paragraph("Python developer with Django experience.")
            document.save(source)
            with patch.dict(os.environ, {}, clear=True):
                result = customize_resume(source, "Python role", "Alex", Path(directory) / "custom.docx")
            self.assertTrue(result.used_fallback)
            self.assertIn("TEMPLATE FALLBACK", result.summary)
            self.assertIn("Django", read_resume(source))

    def test_smtp_success_records_message_id_and_duplicate_is_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            history = Path(directory) / "history.csv"
            with patch.dict(os.environ, {
                "GMAIL_ADDRESS": "smtp-account@example.com",
                "GMAIL_APP_PASSWORD": "dummy-app-password",
                "GMAIL_SMTP_HOST": "smtp.test.invalid",
                "GMAIL_SMTP_PORT": "587",
            }, clear=False):
                result = send_outreach("candidate@example.com", "recruiter@example.com", "Subject", "Body", history_path=history, test_mode=False, confirm=lambda _: True, smtp_factory=FakeSMTP)
                duplicate = send_outreach("candidate@example.com", "recruiter@example.com", "Subject", "Body", history_path=history, test_mode=False, confirm=lambda _: True, smtp_factory=FakeSMTP)
            self.assertEqual(result["status"], "sent")
            self.assertTrue(result["message_id"])
            self.assertEqual(duplicate["status"], "duplicate")
            self.assertEqual(FakeSMTP.last_login, ("smtp-account@example.com", "dummy-app-password"))
            with history.open(newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(rows[0]["status"], "sent")

    def test_simulated_send_is_not_marked_sent(self):
        with tempfile.TemporaryDirectory() as directory:
            history = Path(directory) / "history.csv"
            result = send_outreach("candidate@example.com", "recruiter@example.com", "Subject", "Body", history_path=history, test_mode=True, test_recipient="test@example.com", confirm=lambda _: False, smtp_factory=FakeSMTP)
            self.assertEqual(result["status"], "simulated")
            with history.open(newline="", encoding="utf-8") as file:
                self.assertEqual(next(csv.DictReader(file))["status"], "simulated")


if __name__ == "__main__":
    unittest.main()

