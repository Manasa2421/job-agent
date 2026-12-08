"""Job leads: new job postings the agent finds on the web, with a match score against your resume."""
from datetime import date, timedelta

import storage
from tools.resume_ats import keyword_match

KEEP_DAYS = 21
SPONSORSHIP = ["Sponsors visas", "Does not sponsor", "Not stated"]


def _key(j) -> str:
    return (j.get("link") or f"{j.get('company', '')}|{j.get('title', '')}").strip().lower()


@storage.atomic
def save_job_leads(jobs: list) -> str:
    data = storage.load()
    existing = {_key(j): j for j in data["job_leads"]}
    added = 0
    for j in jobs:
        if not j.get("title") or not j.get("company"):
            continue
        k = _key(j)
        keywords = [str(x) for x in (j.get("keywords") or [])][:20]
        lead = existing.get(k, {"found_on": storage.today()})
        lead.update({
            "title": j.get("title", ""), "company": j.get("company", ""), "location": j.get("location", ""),
            "link": j.get("link", ""), "posted": j.get("posted", ""), "interest": j.get("interest", ""),
            "why_match": j.get("why_match", ""), "keywords": keywords, "match": keyword_match(keywords),
            "sponsorship": j.get("sponsorship") if j.get("sponsorship") in SPONSORSHIP else "Not stated",
            "sponsorship_note": j.get("sponsorship_note", ""),
        })
        if k not in existing:
            added += 1
        existing[k] = lead
    cutoff = (date.today() - timedelta(days=KEEP_DAYS)).isoformat()
    leads = [j for j in existing.values() if j.get("found_on", storage.today()) >= cutoff]
    data["job_leads"] = sorted(leads, key=lambda j: (j.get("found_on", ""), j.get("match") or -1), reverse=True)
    data["job_leads_updated"] = storage.now()
    storage.save(data)
    return (f"Saved {added} new job leads ({len(jobs) - added} were already saved). "
            "They're on the Job updates page with a match score.")


def list_job_leads(days: int = 7) -> str:
    data = storage.load()
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    leads = [j for j in data["job_leads"] if j.get("found_on", "") >= cutoff]
    if not leads:
        return "No job leads yet."
    return "\n".join(
        f"- {j['title']} @ {j['company']} ({j.get('location', '')}) match {j.get('match', '?')}% | "
        f"visa: {j.get('sponsorship', 'Not stated')} | found {j.get('found_on', '')} | {j.get('link', '')}"
        for j in leads)


TOOLS = [
    {
        "name": "save_job_leads",
        "description": ("Save real job postings you found with web search so the user can review and track them. "
                        "Only include postings with a real link you actually found. For each, list 8-15 skill "
                        "keywords from the posting (used to score the match with the user's resume) and what the "
                        "posting says about visa sponsorship: only say 'Sponsors visas' or 'Does not sponsor' if "
                        "the posting itself says so, otherwise 'Not stated'."),
        "input_schema": {
            "type": "object",
            "properties": {
                "jobs": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "company": {"type": "string"},
                            "location": {"type": "string"},
                            "link": {"type": "string"},
                            "posted": {"type": "string", "description": "e.g. '2 days ago' or a date"},
                            "interest": {"type": "string", "description": "Which of the user's interest areas"},
                            "why_match": {"type": "string", "description": "One short line on why it fits"},
                            "keywords": {"type": "array", "items": {"type": "string"},
                                         "description": "8-15 skills/tools from the posting"},
                            "sponsorship": {"type": "string", "enum": SPONSORSHIP},
                            "sponsorship_note": {"type": "string", "description": "Exact short phrase from the posting, if any"},
                        },
                        "required": ["title", "company", "link"],
                    },
                }
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "list_job_leads",
        "description": "Show the job leads found in the last N days (default 7), with match scores.",
        "input_schema": {"type": "object", "properties": {"days": {"type": "integer"}}},
    },
]

FUNCTIONS = {"save_job_leads": save_job_leads, "list_job_leads": list_job_leads}
