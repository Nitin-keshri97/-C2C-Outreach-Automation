import csv
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from job_import import extract_recruiter_email, import_jobs_from_csv, is_eligible_job, save_eligible_jobs


class JobImportTests(unittest.TestCase):
    now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
    valid = {
        "recruiter_email": "Recruiter@Example.com",
        "recruiter_name": "Recruiter",
        "company": "Example",
        "title": "Python Developer",
        "location": "Texas, USA",
        "contract_type": "C2C",
        "posted_at": "2026-12-07T08:00:00+00:00",
        "description": "Backend role",
    }

    def test_email_extraction_and_filter(self):
        self.assertEqual(extract_recruiter_email("Contact TEAM@Example.com today"), "team@example.com")
        self.assertTrue(is_eligible_job(self.valid, ["Python Developer"], self.now))

    def test_exclusions(self):
        for field, value in (("location", "London UK"), ("contract_type", "Full-Time"), ("title", "Java Developer"), ("description", "bench marketing")):
            job = self.valid | {field: value}
            self.assertFalse(is_eligible_job(job, ["Python Developer"], self.now))

    def test_csv_import_and_recruiter_deduplication(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "jobs.csv"
            output = Path(directory) / "recruiters.csv"
            with source.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=self.valid.keys())
                writer.writeheader()
                writer.writerows([self.valid, self.valid | {"title": "Django Developer"}])
            jobs = import_jobs_from_csv(source)
            self.assertEqual(save_eligible_jobs(jobs, output), 1)
            with output.open(newline="", encoding="utf-8") as file:
                self.assertEqual(len(list(csv.DictReader(file))), 1)


if __name__ == "__main__":
    unittest.main()

