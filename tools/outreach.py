"""Recruiter outreach tracker: LinkedIn notes, messages and emails you send to recruiters."""
import csv
import io
import zipfile
from datetime import date, timedelta

import storage

STATUSES = ["Sent", "Accepted", "Replied", "They reached out", "Follow-up sent", "No response", "Closed"]
CHANNELS = ["LinkedIn note", "LinkedIn message", "LinkedIn InMail", "Email", "Other"]
FOLLOW_UP_DAYS = 5


def _find(data, outreach_id):
    return next((o for o in data["outreach"] if o["id"] == outreach_id), None)


def _fmt(o) -> str:
    at = f" @ {o['company']}" if o.get("company") else ""
    role = f" (re: {o['role']})" if o.get("role") else ""
    return f"#{o['id']} {o['name']}{at}{role} - {o['channel']} sent {o['date_sent']} - {o['status']}"


def _add_reminder(data, o) -> str:
    try:
        sent = date.fromisoformat(o["date_sent"])
    except ValueError:
        sent = date.today()
    due = sent + timedelta(days=FOLLOW_UP_DAYS)
    if due < date.today():  # old imported notes: don't flood you with overdue reminders
        return ""
    data["reminders"].append({"id": storage.new_id(data), "text": f"Follow up with {o['name']}"
                              + (f" ({o['company']})" if o.get("company") else "") + " if no reply",
                              "due_date": due.isoformat(), "due_time": "", "app_id": o.get("app_id"),
                              "outreach_id": o["id"], "done": False})
    return f" Follow-up reminder set for {due.isoformat()}."


def _new(data, name, company="", role="", message="", date_sent="", channel="LinkedIn note", profile_url="",
         recruiter_title="", app_id=0, status="Sent", reminder=True) -> tuple:
    date_sent = date_sent or storage.today()
    key = (name.strip().lower(), date_sent)
    if any((o["name"].strip().lower(), o["date_sent"]) == key for o in data["outreach"]):
        return None, "Already logged."
    o = {"id": storage.new_id(data), "name": name.strip(), "recruiter_title": recruiter_title, "company": company,
         "role": role, "channel": channel, "message": message, "date_sent": date_sent, "status": status,
         "profile_url": profile_url, "app_id": app_id or None, "notes": "", "last_updated": storage.today(),
         "direction": "Outgoing", "accepted_on": "", "replied_on": "", "reply": "",
         "history": [{"date": storage.today(), "status": status}]}
    data["outreach"].append(o)
    extra = _add_reminder(data, o) if reminder and status == "Sent" else ""
    return o, extra


@storage.atomic
def log_outreach(name: str, company: str = "", role: str = "", message: str = "", date_sent: str = "",
                 channel: str = "LinkedIn note", profile_url: str = "", recruiter_title: str = "",
                 app_id: int = 0, status: str = "Sent") -> str:
    data = storage.load()
    o, extra = _new(data, name, company, role, message, date_sent, channel, profile_url, recruiter_title,
                    app_id, status)
    if not o:
        return f"{name} on {date_sent or 'today'} is already logged."
    storage.save(data)
    return "Logged: " + _fmt(o) + extra


@storage.atomic
def update_outreach(outreach_id: int, status: str = "", notes: str = "", company: str = "", role: str = "",
                    app_id: int = 0) -> str:
    data = storage.load()
    o = _find(data, outreach_id)
    if not o:
        return f"No outreach with id {outreach_id}."
    if status and status != o["status"]:
        o["status"] = status
        o["history"].append({"date": storage.today(), "status": status})
        if status == "Accepted":
            o["accepted_on"] = storage.today()
        if status == "Replied":
            o["replied_on"] = storage.today()
        if status in ("Replied", "Closed"):  # a reply means the follow-up reminder isn't needed
            for r in data["reminders"]:
                if r.get("outreach_id") == outreach_id:
                    r["done"] = True
    if notes:
        o["notes"] = (o["notes"] + " | " if o["notes"] else "") + notes
    if company:
        o["company"] = company
    if role:
        o["role"] = role
    if app_id:
        o["app_id"] = app_id
    o["last_updated"] = storage.today()
    storage.save(data)
    return "Updated: " + _fmt(o)


def list_outreach(status: str = "", since_days: int = 0, company: str = "") -> str:
    items = storage.load()["outreach"]
    if status:
        items = [o for o in items if o["status"].lower() == status.lower()]
    if company:
        items = [o for o in items if company.lower() in (o.get("company") or "").lower()]
    if since_days:
        cutoff = (date.today() - timedelta(days=since_days)).isoformat()
        items = [o for o in items if o["date_sent"] >= cutoff]
    if not items:
        return "No recruiter outreach logged."
    return "\n".join(_fmt(o) + (f"\n    note: {o['message'][:160]}" if o.get("message") else "") for o in items)


# ---------- LinkedIn data export import ----------

def _col(row: dict, *names) -> str:
    lower = {k.strip().lower(): v for k, v in row.items() if k}
    for n in names:
        if n in lower and lower[n]:
            return lower[n].strip()
    return ""


def _parse_date(text: str) -> str:
    import pandas as pd
    d = pd.to_datetime(text, errors="coerce")
    return "" if pd.isna(d) else d.date().isoformat()


def _invitations_csv(file_bytes: bytes, filename: str) -> str:
    if filename.lower().endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as z:
            match = [n for n in z.namelist() if n.lower().endswith("invitations.csv")]
            if not match:
                raise ValueError("No Invitations.csv in this ZIP. When requesting your LinkedIn data, "
                                 "make sure 'Invitations' is selected.")
            return z.read(match[0]).decode("utf-8-sig", "ignore")
    return file_bytes.decode("utf-8-sig", "ignore")


def import_linkedin_invitations(file_bytes: bytes, filename: str, days: int = 30) -> str:
    """Imports connection notes you SENT from LinkedIn's data export (ZIP or Invitations.csv)."""
    text = _invitations_csv(file_bytes, filename)
    lines = text.splitlines()
    # LinkedIn sometimes puts note lines above the header; start at the header row
    start = next((i for i, l in enumerate(lines) if "direction" in l.lower() or "sent at" in l.lower()), 0)
    rows = list(csv.DictReader(io.StringIO("\n".join(lines[start:]))))
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    data = storage.load()
    added = skipped = 0
    for row in rows:
        if _col(row, "direction").upper() not in ("OUTGOING", ""):
            continue
        message = _col(row, "message")
        when = _parse_date(_col(row, "sent at", "date"))
        name = _col(row, "to")
        if not message or not name or not when or when < cutoff:
            skipped += 1
            continue
        o, _ = _new(data, name, message=message, date_sent=when, channel="LinkedIn note",
                    profile_url=_col(row, "inviteeprofileurl", "invitee profile url"))
        added += 1 if o else 0
        skipped += 0 if o else 1
    storage.save(data)
    return f"Imported {added} LinkedIn notes from the last {days} days ({skipped} skipped: no note, older, or already logged)."


TOOLS = [
    {
        "name": "log_outreach",
        "description": ("Log a note/message the user sent to a recruiter or hiring manager (LinkedIn note, message, "
                        "InMail or email). Adds a follow-up reminder 5 days later. Link to an application id if it's "
                        "about a tracked job."),
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Recruiter's name"},
                "company": {"type": "string"},
                "role": {"type": "string", "description": "Job the note was about"},
                "message": {"type": "string", "description": "The note text, if shared"},
                "date_sent": {"type": "string", "description": "YYYY-MM-DD, default today"},
                "channel": {"type": "string", "enum": CHANNELS},
                "profile_url": {"type": "string"},
                "recruiter_title": {"type": "string"},
                "app_id": {"type": "integer"},
                "status": {"type": "string", "enum": STATUSES},
            },
            "required": ["name"],
        },
    },
    {
        "name": "update_outreach",
        "description": ("Update a recruiter outreach entry: status (Accepted, Replied, ...), notes, company, role or "
                        "linked application id."),
        "input_schema": {
            "type": "object",
            "properties": {
                "outreach_id": {"type": "integer"},
                "status": {"type": "string", "enum": STATUSES},
                "notes": {"type": "string"},
                "company": {"type": "string"},
                "role": {"type": "string"},
                "app_id": {"type": "integer"},
            },
            "required": ["outreach_id"],
        },
    },
    {
        "name": "list_outreach",
        "description": "List recruiter outreach, optionally filtered by status, company or since_days.",
        "input_schema": {"type": "object", "properties": {
            "status": {"type": "string"}, "since_days": {"type": "integer"}, "company": {"type": "string"}}},
    },
]

FUNCTIONS = {"log_outreach": log_outreach, "update_outreach": update_outreach, "list_outreach": list_outreach}
