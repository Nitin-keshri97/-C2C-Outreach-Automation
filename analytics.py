"""Generate a dependency-free dark HTML analytics report."""

import html
from datetime import datetime
from pathlib import Path

from client_config import TARGET_JOB_ROLES
from gmail_sender import load_history
from job_import import import_jobs_from_csv, is_eligible_job


def _metrics(recruiters_path: str | Path, history_path: str | Path, jobs_path: str | Path) -> tuple[dict[str, object], list[dict[str, str]]]:
    recruiters_file = Path(recruiters_path)
    recruiters = []
    if recruiters_file.exists():
        import csv
        with recruiters_file.open(newline="", encoding="utf-8") as file:
            recruiters = list(csv.DictReader(file))
    history = load_history(history_path)
    jobs_file = Path(jobs_path)
    eligible_jobs = sum(is_eligible_job(job, TARGET_JOB_ROLES) for job in import_jobs_from_csv(jobs_file)) if jobs_file.exists() else 0
    sent = [row for row in history if row.get("status") == "sent"]
    replies = [row for row in sent if row.get("reply_status") == "replied"]
    metrics = {
        "Total recruiters": len(recruiters),
        "Eligible jobs": eligible_jobs,
        "Emails sent": len(sent),
        "Failed emails": sum(row.get("status") == "failed" for row in history),
        "Pending outreach": sum(row.get("reply_status") != "replied" for row in sent),
        "Replies received": len(replies),
        "Follow-ups sent": sum(row.get("followup_sent") == "yes" for row in sent),
        "Response rate": f"{(len(replies) / len(sent) * 100) if sent else 0:.1f}%",
    }
    recent = sorted(history, key=lambda row: row.get("timestamp", ""), reverse=True)[:10]
    return metrics, recent


def generate_report(
    output_path: str | Path = "analytics_report.html",
    recruiters_path: str | Path = "recruiters.csv",
    history_path: str | Path = "email_sent_history.csv",
    jobs_path: str | Path = "sample_jobs.csv",
) -> Path:
    metrics, recent = _metrics(recruiters_path, history_path, jobs_path)
    cards = "".join(f"<div class='card'><span>{html.escape(label)}</span><strong>{html.escape(str(value))}</strong></div>" for label, value in metrics.items())
    rows = "".join(
        "<tr>" + "".join(f"<td>{html.escape(row.get(field, ''))}</td>" for field in ("timestamp", "recruiter_email", "subject", "status", "reply_status")) + "</tr>"
        for row in recent
    ) or "<tr><td colspan='5'>No outreach history yet.</td></tr>"
    document = f"""<!doctype html>
<html><head><meta charset='utf-8'><title>C2C Outreach Analytics</title>
<style>body{{background:#111827;color:#e5e7eb;font:15px system-ui;margin:0;padding:32px}}h1{{margin-top:0}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}}.card{{background:#1f2937;border:1px solid #374151;border-radius:10px;padding:16px}}.card span{{display:block;color:#9ca3af;font-size:13px}}.card strong{{display:block;font-size:28px;margin-top:8px;color:#93c5fd}}table{{width:100%;border-collapse:collapse;margin-top:28px;background:#1f2937}}th,td{{padding:11px;text-align:left;border-bottom:1px solid #374151}}th{{color:#93c5fd}}</style></head>
<body><h1>C2C Outreach Analytics</h1><div class='grid'>{cards}</div><h2>Recent outreach history</h2><table><thead><tr><th>Timestamp</th><th>Recruiter</th><th>Subject</th><th>Status</th><th>Reply</th></tr></thead><tbody>{rows}</tbody></table><p>Generated {datetime.now().astimezone().isoformat(timespec='seconds')}</p></body></html>"""
    output = Path(output_path)
    output.write_text(document, encoding="utf-8")
    return output

