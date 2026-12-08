"""Weekly report, skill gaps and Excel export."""
import io
from collections import Counter
from datetime import date, timedelta

import storage

RESPONSE_STATUSES = ("Interviewing", "Offer", "Rejected")


def _in(day: str, start: date, end: date) -> bool:
    return bool(day) and start.isoformat() <= day[:10] <= end.isoformat()


def week_stats(weeks_ago: int = 0) -> dict:
    data = storage.load()
    end = date.today() - timedelta(days=7 * weeks_ago)
    start = end - timedelta(days=6)
    days = [start + timedelta(days=i) for i in range(7)]
    apps = data["applications"]
    applied = [a for a in apps if _in(a.get("date_applied", ""), start, end)]
    changes = Counter()
    for a in apps:
        for h in a.get("history", []):
            if _in(h.get("date", ""), start, end) and h.get("status") in ("Interviewing", "Offer", "Rejected"):
                changes[h["status"]] += 1
    outreach = data.get("outreach", [])
    sent = [o for o in outreach if o.get("direction", "Outgoing") == "Outgoing" and _in(o["date_sent"], start, end)]
    replies = [o for o in outreach if _in(o.get("replied_on", ""), start, end)]
    accepted = [o for o in outreach if _in(o.get("accepted_on", ""), start, end)]
    return {
        "start": start.isoformat(), "end": end.isoformat(),
        "per_day": {d.strftime("%m/%d %a"): sum(1 for a in applied if a["date_applied"][:10] == d.isoformat())
                    for d in days},
        "applied": len(applied), "interviews": changes["Interviewing"], "offers": changes["Offer"],
        "rejections": changes["Rejected"], "notes_sent": len(sent), "replies": len(replies),
        "accepted": len(accepted),
        "by_interest": dict(Counter(a["interest"] for a in applied)),
    }


def response_rate(days: int = 30):
    """Share of applications (applied in the last N days) that got any answer."""
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    apps = [a for a in storage.load()["applications"] if (a.get("date_applied") or "") >= cutoff]
    if not apps:
        return None, 0
    answered = sum(1 for a in apps if a["status"] in RESPONSE_STATUSES)
    return round(100 * answered / len(apps)), len(apps)


def skill_gaps() -> list:
    """[(skill, times_missing, how_often_required)] across all ATS checks, most common first."""
    history = storage.load()["ats_history"]
    missing, required, label = Counter(), Counter(), {}
    for h in history:
        for k in h.get("missing_required", []):
            key = k.split("|")[0].strip().lower()
            label.setdefault(key, k.split("|")[0].strip())
            missing[key] += 1
            required[key] += 1
        for k in h.get("missing_preferred", []):
            key = k.split("|")[0].strip().lower()
            label.setdefault(key, k.split("|")[0].strip())
            missing[key] += 1
    return [(label[k], n, required[k]) for k, n in missing.most_common()]


def weekly_report() -> str:
    w, prev = week_stats(0), week_stats(1)
    rate, n = response_rate(30)
    gaps = skill_gaps()[:5]
    lines = [f"WEEKLY REPORT ({w['start']} to {w['end']})",
             f"Applications sent: {w['applied']} (previous week: {prev['applied']})",
             f"Interviews: {w['interviews']} | Offers: {w['offers']} | Rejections: {w['rejections']}",
             f"Recruiter notes sent: {w['notes_sent']} | Accepted: {w['accepted']} | Replies: {w['replies']}",
             f"Response rate (last 30 days): {rate}% of {n} applications" if rate is not None
             else "Response rate: no applications in the last 30 days yet",
             "By interest: " + (", ".join(f"{k}: {v}" for k, v in w["by_interest"].items()) or "-")]
    if gaps:
        lines.append("Most common missing skills: " + ", ".join(f"{s} ({n}x)" for s, n, _ in gaps))
    return "\n".join(lines)


def excel_bytes() -> bytes:
    import pandas as pd
    data = storage.load()
    sheets = {
        "Applications": [{k: a.get(k, "") for k in ("id", "company", "role", "interest", "status", "ats_score",
                                                    "date_applied", "last_updated", "location", "job_link", "notes")}
                         for a in data["applications"]],
        "Recruiters": [{k: o.get(k, "") for k in ("name", "recruiter_title", "company", "role", "channel", "status",
                                                 "date_sent", "accepted_on", "replied_on", "profile_url", "message",
                                                 "reply")} for o in data["outreach"]],
        "Job leads": [{k: j.get(k, "") for k in ("found_on", "title", "company", "location", "match", "sponsorship",
                                                "posted", "link")} for j in data["job_leads"]],
        "Reminders": [{k: r.get(k, "") for k in ("due_date", "due_time", "text", "done")} for r in data["reminders"]],
        "Wishlist": [{k: w.get(k, "") for k in ("category", "item", "remind_date", "notes", "done")}
                     for w in data["wishlist"]],
    }
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for name, rows in sheets.items():
            df = pd.DataFrame(rows) if rows else pd.DataFrame({"(empty)": []})
            df.to_excel(writer, sheet_name=name, index=False)
            ws = writer.sheets[name]
            for col in ws.columns:
                width = max((len(str(c.value)) for c in col if c.value is not None), default=8)
                ws.column_dimensions[col[0].column_letter].width = min(max(width + 2, 10), 60)
    return buf.getvalue()


TOOLS = [
    {
        "name": "weekly_report",
        "description": "Get the user's weekly job-search report: applications, interviews, replies, response rate, skill gaps.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

FUNCTIONS = {"weekly_report": weekly_report}
