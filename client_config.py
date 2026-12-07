"""Candidate and job-search configuration for the outreach system."""

from dataclasses import dataclass
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

if load_dotenv:
    load_dotenv(Path(__file__).resolve().parent / ".env", override=False)


@dataclass(frozen=True)
class CandidateProfile:
    name: str
    email: str
    skills: tuple[str, ...]
    work_authorization: str = "USA"
    preferred_contract: str = "C2C"


CANDIDATES = [
    CandidateProfile(
        name=os.getenv("CANDIDATE_NAME", "Nitin Kumar"),
        email=os.getenv("GMAIL_ADDRESS", "nitin.kumar@example.com"),
        skills=("Python", "Django", "REST API", "AWS"),
    )
]

# Keep this list easy to edit for each outreach campaign.
TARGET_JOB_ROLES = ["Python Developer", "Backend Developer", "Django Developer"]

