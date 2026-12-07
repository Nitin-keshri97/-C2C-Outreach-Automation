"""Import, filter, and store authorized job posts using CSV files."""

import csv
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable


EMAIL_PATTERN = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
EXCLUDED_TERMS = ("bench marketing", "full-time", "full time")


def extract_recruiter_email(text: str) -> str | None:
    """Return the first email address in text, if one exists."""
    match = EMAIL_PATTERN.search(text or "")
    return match.group(0).lower() if match else None


def _parse_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _contains_usa(location: str) -> bool:
    text = (location or "").lower()
    return bool(re.search(r"\b(usa|u\.s\.a\.?|united states|us)\b", text))


def _role_matches(title: str, target_roles: Iterable[str]) -> bool:
    title_lower = (title or "").lower()
    return any(role.lower() in title_lower for role in target_roles)


def is_eligible_job(
    job: dict[str, str],
    target_roles: Iterable[str],
    now: datetime | None = None,
) -> bool:
    """Apply the Phase 1/2 eligibility rules to one job record."""
    title = job.get("title", "")
    description = job.get("description", "")
    contract_type = job.get("contract_type", "").lower()
    haystack = f"{title} {description}".lower()
    posted_at = _parse_datetime(job.get("posted_at", ""))
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)

    if not extract_recruiter_email(job.get("recruiter_email", "") or job.get("description", "")):
        return False
    if not _contains_usa(job.get("location", "")):
        return False
    if "c2c" not in contract_type and "corp to corp" not in contract_type:
        return False
    if not _role_matches(title, target_roles):
        return False
    if posted_at is None or posted_at < current - timedelta(hours=24) or posted_at > current:
        return False
    if any(term in haystack for term in EXCLUDED_TERMS):
        return False
    return True


def import_jobs_from_csv(path: str | Path) -> list[dict[str, str]]:
    """Read authorized job posts from a CSV file."""
    with Path(path).open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def parse_manual_job(text: str) -> dict[str, str]:
    """Parse a simple key: value job block supplied by a user."""
    job: dict[str, str] = {}
    for line in text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            job[key.strip().lower().replace(" ", "_")] = value.strip()
    return job


def save_eligible_jobs(jobs: Iterable[dict[str, str]], path: str | Path) -> int:
    """Append eligible jobs while keeping one record per recruiter email."""
    output = Path(path)
    fields = ["recruiter_email", "recruiter_name", "company", "title", "location", "contract_type", "posted_at", "source", "description"]
    existing: dict[str, dict[str, str]] = {}
    if output.exists():
        with output.open(newline="", encoding="utf-8") as file:
            for row in csv.DictReader(file):
                email = extract_recruiter_email(row.get("recruiter_email", ""))
                if email:
                    existing[email] = row

    for job in jobs:
        email = extract_recruiter_email(job.get("recruiter_email", "") or job.get("description", ""))
        if email and email not in existing:
            existing[email] = {field: job.get(field, "") for field in fields}
            existing[email]["recruiter_email"] = email

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(existing.values())
    return len(existing)

