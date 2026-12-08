"""Imports LinkedIn's official data download (ZIP): Messages, Connections and Invitations.
Matches them up so you can see what you sent, to whom, who accepted and who replied."""
import csv
import io
import re
import zipfile
from collections import Counter
from datetime import date, timedelta

import storage
from tools.outreach import _new

RECRUITER_WORDS = ["recruit", "talent", "sourcer", "sourcing", "hiring", "staffing", "headhunt",
                   "acquisition", "people partner", "human resources", "hr "]
JOB_WORDS = ["role", "position", "opportunit", "hiring", "job", "resume", "interview", "recruit", "candidate",
             "opening", "apply", "applied", "application", "referral", "refer"]


def is_recruiter_title(title: str) -> bool:
    t = (title or "").lower() + " "
    return any(w in t for w in RECRUITER_WORDS)


def _read_csv(text: str, header_hint: str) -> list:
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if header_hint in l.lower()), 0)
    rows = []
    for row in csv.DictReader(io.StringIO("\n".join(lines[start:]))):
        clean = {}
        for k, v in row.items():
            if isinstance(v, list):  # a row with extra commas: keep the extra text, don't crash
                v = ", ".join(x for x in v if x)
            clean[(k or "_extra").strip().lower()] = (v or "").strip()
        rows.append(clean)
    return rows


def _date(text: str) -> str:
    import pandas as pd
    d = pd.to_datetime(text, errors="coerce", utc=True)
    return "" if pd.isna(d) else d.date().isoformat()


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()


def _files(file_bytes: bytes, filename: str) -> dict:
    """Returns {'messages': text, 'connections': text, 'invitations': text} for whatever is present."""
    out = {}
    def put(name, data):
        n = name.lower().rsplit("/", 1)[-1]
        for key in ("messages", "connections", "invitations"):
            if n == f"{key}.csv":
                out[key] = data.decode("utf-8-sig", "ignore")
    if filename.lower().endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as z:
            for name in z.namelist():
                put(name, z.read(name)) if name.lower().endswith(".csv") else None
    else:
        put(filename, file_bytes)
    return out


def _find_person(data, name: str, when: str, window: int = 3):
    try:
        d = date.fromisoformat(when)
    except ValueError:
        return None
    for o in data["outreach"]:
        if o["name"].lower() == name.lower():
            try:
                if abs((date.fromisoformat(o["date_sent"]) - d).days) <= window:
                    return o
            except ValueError:
                pass
    return None


def _set_status(o, status, when=""):
    rank = {"Sent": 0, "Follow-up sent": 1, "No response": 1, "Accepted": 2, "They reached out": 3, "Replied": 3, "Closed": 4}
    if rank.get(status, 0) > rank.get(o["status"], 0):
        o["status"] = status
        o["history"].append({"date": when or storage.today(), "status": status})


@storage.atomic
def import_linkedin_export(file_bytes: bytes, filename: str, days: int = 30, my_name: str = "") -> str:
    files = _files(file_bytes, filename)
    if not files:
        raise ValueError("Couldn't find Messages.csv, Connections.csv or Invitations.csv. Upload the ZIP that "
                         "LinkedIn emailed you (with Messages, Connections and Invitations selected).")
    data = storage.load()
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    report = []

    # 1. Connections: who you're connected to (accepted), with title and company
    contacts = {}
    if "connections" in files:
        for r in _read_csv(files["connections"], "first name"):
            name = f"{r.get('first name', '')} {r.get('last name', '')}".strip()
            if name:
                contacts[name.lower()] = {"name": name, "title": r.get("position", ""), "company": r.get("company", ""),
                                          "profile_url": r.get("url", ""), "connected_on": _date(r.get("connected on", ""))}
        data["contacts"] = [c for c in contacts.values() if is_recruiter_title(c["title"])]
        report.append(f"{len(contacts)} connections read, {len(data['contacts'])} of them are recruiters/talent people")

    def enrich(o):
        c = contacts.get(o["name"].lower())
        if not c:
            return
        o["company"] = o.get("company") or c["company"]
        o["recruiter_title"] = o.get("recruiter_title") or c["title"]
        o["profile_url"] = o.get("profile_url") or c["profile_url"]
        if c["connected_on"] and c["connected_on"] >= (date.fromisoformat(o["date_sent"]) - timedelta(days=1)).isoformat():
            o["accepted_on"] = c["connected_on"]
            _set_status(o, "Accepted", c["connected_on"])

    # 2. Invitations: connection notes still waiting
    added_inv = 0
    if "invitations" in files:
        for r in _read_csv(files["invitations"], "direction"):
            if r.get("direction", "").upper() != "OUTGOING" or not r.get("message"):
                continue
            when, name = _date(r.get("sent at", "")), r.get("to", "")
            if not when or not name or when < cutoff or _find_person(data, name, when):
                continue
            o, _ = _new(data, name, message=_clean(r["message"]), date_sent=when, channel="LinkedIn note",
                        profile_url=r.get("inviteeprofileurl", ""))
            if o:
                o["direction"] = "Outgoing"
                added_inv += 1
        report.append(f"{added_inv} pending connection notes added")

    # 3. Messages: notes/messages you sent, replies, and recruiters who reached out to you
    added_msg = replies = inbound = 0
    if "messages" in files:
        rows = [r for r in _read_csv(files["messages"], "conversation id") if r.get("content")]
        me = my_name.strip().lower()
        if not me:
            counts = Counter()
            for r in rows:
                counts[r.get("from", "").lower()] += 1
                for t in r.get("to", "").split(","):
                    counts[t.strip().lower()] += 1
            me = counts.most_common(1)[0][0] if counts else ""
        convs = {}
        for r in rows:
            convs.setdefault(r.get("conversation id", ""), []).append(r)
        for msgs in convs.values():
            msgs.sort(key=lambda r: r.get("date", ""))
            first = msgs[0]
            mine = first.get("from", "").lower() == me
            other = first.get("to", "") if mine else first.get("from", "")
            if "," in other or not other:  # skip group chats
                continue
            when = _date(first.get("date", ""))
            if not when or when < cutoff:
                continue
            text = " ".join(_clean(m["content"]) for m in msgs).lower()
            looks_job = is_recruiter_title(contacts.get(other.lower(), {}).get("title", "")) or any(w in text for w in JOB_WORDS)
            existing = _find_person(data, other, when)
            if not looks_job and not existing:
                continue
            their = [m for m in msgs if m.get("from", "").lower() != me]
            if mine:
                o = existing
                if not o:
                    o, _ = _new(data, other, message=_clean(first["content"]), date_sent=when,
                                channel="LinkedIn message", profile_url=first.get("recipient profile urls", ""),
                                reminder=False)
                    added_msg += 1 if o else 0
                if o and their:
                    o["replied_on"] = _date(their[0].get("date", ""))
                    o["reply"] = _clean(their[-1]["content"])[:500]
                    _set_status(o, "Replied", o["replied_on"])
                    replies += 1
            elif not existing:
                o, _ = _new(data, other, message="", date_sent=when, channel="LinkedIn message",
                            profile_url=first.get("sender profile url", ""), status="They reached out", reminder=False)
                if o:
                    o["direction"] = "Inbound"
                    o["reply"] = _clean(their[-1]["content"])[:500] if their else ""
                    inbound += 1
        report.append(f"{added_msg} sent messages added, {replies} replies found, {inbound} recruiters who reached out to you")

    # 4. Match everything with connections (accepted + company/title)
    for o in data["outreach"]:
        enrich(o)
    accepted = sum(1 for o in data["outreach"] if o.get("accepted_on"))
    report.append(f"{accepted} people accepted your connection request")
    storage.save(data)
    return "Imported from LinkedIn: " + "; ".join(report) + "."
