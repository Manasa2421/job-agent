"""📰 Job updates: jobs found by Manu Agent (daily alerts + on demand), best matches first."""
from datetime import date, timedelta

import streamlit as st

import storage
from scheduler import job_alert_prompt
from tools.applications import add_application
from views.common import flash, is_running, role_sections, show_flash, start_task, task_box

VISA_BADGE = {"Sponsors visas": "🟢 Sponsors visas", "Does not sponsor": "🔴 Does not sponsor",
              "Not stated": "⚪ Sponsorship not stated"}


def match_badge(m):
    if m is None:
        return "Match: upload resume to score"
    return f"{'🟢' if m >= 70 else '🟡' if m >= 45 else '🔴'} {m}% match"


def jobs_page():
    st.header("📰 Job updates")
    show_flash()
    data = storage.load()
    s = data["settings"]
    interests = data["interests"]

    if s.get("job_alerts", True):
        st.caption(f"🔔 Daily job alerts are **on**: Manu Agent searches every morning after {s.get('job_alert_time')} "
                   f"in {s.get('job_location') or 'the US'}. Change this in ⚙️ Settings.")
    else:
        st.caption("🔕 Daily job alerts are off. Turn them on in ⚙️ Settings.")
    if data["scheduler"].get("last_job_alert_summary"):
        with st.expander(f"Latest daily search ({data['scheduler'].get('last_job_alert', '')})"):
            st.markdown(data["scheduler"]["last_job_alert_summary"])

    with st.expander("🔎 Search now", expanded=is_running("jobs:search")):
        where = st.text_input("Location or preferences", value=s.get("job_location", ""),
                              placeholder="Dallas, TX or remote, entry level")
        if st.button("Find new jobs for me", type="primary", disabled=is_running("jobs:search")):
            prompt = job_alert_prompt(dict(s, job_location=where), interests).replace(
                "Daily job alert.", "Find jobs now.").replace("last 24-48 hours", "last 7 days")
            start_task("jobs:search", "Searching the web for new jobs", prompt, web=True, max_searches=8)
            st.rerun()
    task_box("jobs:search")

    leads = data["job_leads"]
    if not leads:
        st.info("No jobs found yet. Click **Search now** above, or wait for tomorrow morning's daily search.")
        return

    f1, f2, f3 = st.columns(3)
    period = f1.selectbox("Found", ["Today", "Last 7 days", "Last 21 days"], index=1)
    sort = f2.selectbox("Sort by", ["Best match", "Newest"])
    hide_no_visa = f3.toggle("Hide 'does not sponsor'", value=bool(s.get("needs_sponsorship")))
    days = {"Today": 0, "Last 7 days": 7, "Last 21 days": 21}[period]
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    rows = [j for j in leads if j.get("found_on", "") >= cutoff]
    if hide_no_visa:
        rows = [j for j in rows if j.get("sponsorship") != "Does not sponsor"]
    if sort == "Best match":
        rows.sort(key=lambda j: (j.get("match") is not None, j.get("match") or 0), reverse=True)
    else:
        rows.sort(key=lambda j: j.get("found_on", ""), reverse=True)
    st.caption(f"{len(rows)} jobs · last updated {data['job_leads_updated']}")

    tracked = {a.get("job_link") for a in data["applications"] if a.get("job_link")}
    today = storage.today()

    def render(items, key):
        for i, j in enumerate(items):
            with st.container(border=True):
                new = "🆕 " if j.get("found_on") == today else ""
                st.markdown(f"{new}**{j['title']}** at **{j['company']}**")
                meta = [x for x in [j.get("location"), j.get("posted") and f"posted {j['posted']}",
                                    f"found {j.get('found_on', '')}"] if x]
                st.caption(" | ".join(meta))
                st.markdown(f"{match_badge(j.get('match'))} &nbsp;·&nbsp; "
                            f"{VISA_BADGE.get(j.get('sponsorship', 'Not stated'))}")
                if j.get("sponsorship_note"):
                    st.caption(f"Posting says: \"{j['sponsorship_note']}\"")
                if j.get("why_match"):
                    st.write(j["why_match"])
                c1, c2 = st.columns(2)
                if j.get("link"):
                    c1.link_button("Open job posting", j["link"], width="stretch")
                if j.get("link") and j["link"] in tracked:
                    c2.caption("✅ In your applications")
                elif c2.button("Save to my applications", key=f"lead{key}{i}", width="stretch"):
                    add_application(j["company"], j["title"],
                                    j.get("interest") or (interests[0] if interests else "Other"),
                                    status="Saved", job_link=j.get("link", ""), location=j.get("location", ""),
                                    notes=j.get("why_match", ""))
                    flash(f"Saved {j['title']} at {j['company']}. Open Applications > Apply helper to prepare it.")
                    st.rerun()

    role_sections(rows, render)
