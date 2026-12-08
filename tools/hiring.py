"""'Hiring now': open roles at your recruiters' companies and public #hiring posts, found with web search."""
from datetime import datetime

import storage
from tools.roles import is_data_role


@storage.atomic
def save_hiring_signals(signals: list) -> str:
    data = storage.load()
    clean = []
    for s in signals:
        if not s.get("company") or not s.get("role"):
            continue
        clean.append({k: s.get(k, "") for k in ("company", "role", "link", "posted", "location", "recruiter", "source", "note")})
    data["hiring"] = clean
    data["hiring_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    storage.save(data)
    n_data = sum(1 for s in clean if is_data_role(s["role"]))
    return f"Saved {len(clean)} hiring signals ({n_data} Data/AI Data Engineer roles)."


def list_recruiter_contacts(company: str = "") -> str:
    data = storage.load()
    people = {}
    for c in data.get("contacts", []):
        people[c["name"].lower()] = f"{c['name']} - {c['title']} @ {c['company']} (connected {c['connected_on']})"
    for o in data["outreach"]:
        people.setdefault(o["name"].lower(), f"{o['name']} - {o.get('recruiter_title', '')} @ {o.get('company', '')}")
        people[o["name"].lower()] += f" | you messaged: {o['date_sent']}, status {o['status']}"
    rows = [v for v in people.values() if not company or company.lower() in v.lower()]
    return "\n".join(rows) if rows else "No recruiter contacts yet."


TOOLS = [
    {
        "name": "save_hiring_signals",
        "description": ("Save what you found with web search about who is actively hiring: open roles at the user's "
                        "recruiters' companies and recruiters' public #hiring posts. Only real findings with links."),
        "input_schema": {
            "type": "object",
            "properties": {
                "signals": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "company": {"type": "string"},
                            "role": {"type": "string"},
                            "link": {"type": "string"},
                            "posted": {"type": "string"},
                            "location": {"type": "string"},
                            "recruiter": {"type": "string", "description": "The user's recruiter contact at this company, if any"},
                            "source": {"type": "string", "description": "e.g. company careers page, LinkedIn #hiring post"},
                            "note": {"type": "string", "description": "One line: why it matters / suggested next step"},
                        },
                        "required": ["company", "role", "link"],
                    },
                }
            },
            "required": ["signals"],
        },
    },
    {
        "name": "list_recruiter_contacts",
        "description": "List the user's recruiter contacts (from LinkedIn connections and outreach), optionally by company.",
        "input_schema": {"type": "object", "properties": {"company": {"type": "string"}}},
    },
]

FUNCTIONS = {"save_hiring_signals": save_hiring_signals, "list_recruiter_contacts": list_recruiter_contacts}
