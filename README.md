# C2C Recruitment and Outreach Automation System

Phases 1–7 provide a small, local-only workflow. It reads authorized job posts from CSV (or a manually entered `key: value` block), extracts recruiter emails, filters eligible USA C2C roles posted in the last 24 hours, writes unique recruiters to `recruiters.csv`, optionally customizes resumes with Groq, drafts outreach, sends confirmed Gmail SMTP messages, detects replies, schedules one follow-up after seven days, and generates a dark HTML report.

## Installation

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` with a Groq key and Gmail App Password when using real services. Never use a normal Gmail password. The CLI loads `.env` automatically.

## Run

```powershell
python main.py
```

Choose **1** and accept the default sample path to process `sample_jobs.csv`.

Choose **4** to read a DOCX/PDF resume and create `customized_resume.docx`. Groq customization uses `GROQ_API_KEY`; without it, the clearly labeled TEMPLATE FALLBACK is used. PDF export is attempted only when `docx2pdf` and its local Word conversion support are available.

Choose **5** to preview and send a test email. Test mode routes mail to `GMAIL_TEST_RECIPIENT`, requires typing `YES` for each send, and writes successful, simulated, duplicate, and failed outcomes to `email_sent_history.csv`. A successful send is never recorded for simulated or failed SMTP operations.

Choose **6** to scan Gmail headers for replies. Choose **7** to preview due follow-ups; test mode is the default and each message needs explicit `YES` approval. Choose **8** to create `analytics_report.html`.

Choose **10** for the complete pipeline. Select a candidate, provide a resume path, select an eligible recruiter job, review the generated resume and complete email preview, then type `YES` to approve the send. Test recipient mode is enabled by default and duplicate prevention remains active.

The demo candidate defaults to `Nitin Kumar` and uses `GMAIL_ADDRESS` as the sender identity, so SMTP authentication and the resume/email identity stay aligned. Set `CANDIDATE_NAME` to change the display name.

## Fictional demo workflow

This workflow uses only the included fictional data and does not send mail:

```powershell
Copy-Item sample_email_sent_history.csv email_sent_history.csv
.\.venv\Scripts\python.exe main.py
```

In the menu, choose **1** (sample import), **7** (test mode; do not type `YES`), and **8** (report). The demo history is not a real delivery or reply result. Delete the copied history when finished if desired.

CSV input fields: `recruiter_email`, `recruiter_name`, `company`, `title`, `location`, `contract_type`, `posted_at` (ISO 8601), `source`, and `description`.

## Test

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

The end-to-end pipeline test uses mocked customization, SMTP, and analytics calls; automated tests never send real mail.

The sample data includes eligible, duplicate, wrong-location, wrong-role, full-time, stale, and bench-marketing records. No LinkedIn access is automated or bypassed. Automated tests use mocked Groq, SMTP, and IMAP responses; no real email is sent.

## Privacy and limitations

`.env`, CSV history, generated reports, DOCX files, and PDF files are excluded by `.gitignore`. Groq calls, Gmail SMTP, Gmail IMAP, and local PDF export require the corresponding credentials/tools and are not live-verified by the test suite. The system does not fetch jobs from LinkedIn or any other restricted site.

