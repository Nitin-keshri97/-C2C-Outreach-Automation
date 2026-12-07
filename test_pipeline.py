import csv
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from client_config import CandidateProfile
from pipeline import run_pipeline


class PipelineTests(unittest.TestCase):
    def test_complete_pipeline_passes_job_description_attachment_and_report(self):
        candidate = CandidateProfile("Alex Johnson", "alex@example.com", ("Python",))
        job = {
            "recruiter_email": "recruiter@example.com",
            "title": "Python Developer",
            "company": "Example Co",
            "description": "Build Python APIs for the platform.",
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            resume = root / "resume.docx"
            resume.write_text("fictional resume", encoding="utf-8")
            history = root / "history.csv"
            customized = root / "customized_resume_Alex_Johnson.docx"
            customization = SimpleNamespace(
                output_docx=customized,
                outreach_email="Subject: Python opportunity\n\nHi Recruiter,\nThis profile may fit the role.",
            )
            calls = {}

            def fake_customizer(resume_path, description, name, output_docx):
                calls["customizer"] = (resume_path, description, name, output_docx)
                return customization

            def fake_sender(*args, **kwargs):
                calls["sender"] = (args, kwargs)
                return {"status": "simulated", "message_id": ""}

            def fake_report(*args):
                calls["report"] = args
                return root / "analytics_report.html"

            result = run_pipeline(candidate, resume, job, history, root, test_mode=True, test_recipient="test@example.com", confirm=lambda _: False, customizer=fake_customizer, sender=fake_sender, report_generator=fake_report)
            self.assertEqual(result.status, "simulated")
            self.assertEqual(calls["customizer"][1], job["description"])
            self.assertEqual(calls["sender"][0][2], "Python opportunity")
            self.assertEqual(calls["sender"][0][4], customization.output_docx)
            self.assertTrue(calls["report"])

    def test_pipeline_surfaces_smtp_error_and_failed_send_can_retry(self):
        candidate = CandidateProfile("Nitin Kumar", "nitin@example.com", ("Python",))
        job = {"recruiter_email": "recruiter@example.com", "title": "Python Developer", "description": "Python APIs"}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            customization = SimpleNamespace(output_docx=root / "resume.docx", outreach_email="Subject: Test\n\nBody")
            customization.output_docx.write_text("resume", encoding="utf-8")
            calls = {"send": 0}

            def fake_customizer(*_args, **_kwargs):
                return customization

            def fake_sender(*_args, **_kwargs):
                calls["send"] += 1
                return {"status": "failed", "error": "SMTPAuthenticationError: invalid credentials"}

            def fake_report(*_args):
                return root / "analytics_report.html"

            first = run_pipeline(candidate, root / "source.docx", job, root / "history.csv", root, customizer=fake_customizer, sender=fake_sender, report_generator=fake_report)
            second = run_pipeline(candidate, root / "source.docx", job, root / "history.csv", root, customizer=fake_customizer, sender=fake_sender, report_generator=fake_report)
            self.assertIn("SMTPAuthenticationError", first.message)
            self.assertEqual(second.status, "failed")
            self.assertEqual(calls["send"], 2)


if __name__ == "__main__":
    unittest.main()

