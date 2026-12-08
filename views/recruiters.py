"""🤝 Recruiters: messages you sent, who accepted and replied, contacts, who's hiring, message writer."""
import zipfile
from datetime import date, timedelta

import pandas as pd
import streamlit as st

import storage
from tools.applications import add_application
from tools.linkedin import import_linkedin_export
from tools.outreach import CHANNELS, STATUSES as OUTREACH_STATUSES, log_outreach, update_outreach
from tools.roles import is_data_role
import core
import tasks
from views.common import flash, is_running, role_sections, show_flash, start_task, task_box

# ---------- Recruiters ----------
STATUS_ICON = {"Sent": "📤", "Accepted": "✅", "Replied": "💬", "They reached out": "📥", "Follow-up sent": "🔁",
               "No response": "⌛", "Closed": "📁"}


def recruiters_page():
    st.header("🤝 Recruiters")
    st.caption("Every note you sent, who accepted, who replied, and which recruiters are hiring right now.")
    show_flash()
    t_msgs, t_write, t_people, t_hiring, t_log, t_import = st.tabs(
        ["📨 Messages I sent", "✍️ Write a message", "👥 Recruiter contacts", "🔥 Hiring now", "✏️ Log a note",
         "📥 Import from LinkedIn"])
    data = storage.load()
    with t_msgs:
        messages_view(data["outreach"])
    with t_write:
        writer_view(data)
    with t_people:
        contacts_view(data)
    with t_hiring:
        hiring_view(data)
    with t_log:
        log_view(data)
    with t_import:
        import_view()


def messages_view(items):
    if not items:
        st.info("Nothing yet. Import from LinkedIn (last tab), log a note, or tell Manu Agent in Chat.")
        return
    week_ago = (date.today() - timedelta(days=7)).isoformat()
    sent = [o for o in items if o.get("direction", "Outgoing") == "Outgoing"]
    accepted = sum(1 for o in sent if o.get("accepted_on") or o["status"] == "Accepted")
    replied = sum(1 for o in sent if o["status"] == "Replied")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Sent (7 days)", sum(1 for o in sent if o["date_sent"] >= week_ago))
    c2.metric("Total sent", len(sent))
    c3.metric("Accepted", accepted)
    c4.metric("Replied", replied)
    c5.metric("Reply rate", f"{round(100 * replied / len(sent))}%" if sent else "-")

    f1, f2 = st.columns([2, 3])
    show = f1.selectbox("Show", ["All", "Waiting for reply", "Accepted", "Replied", "They reached out"])
    query = f2.text_input("Search name or company", placeholder="e.g. Capital One")
    def keep(o):
        if show == "Waiting for reply" and o["status"] not in ("Sent", "Accepted", "Follow-up sent"):
            return False
        if show in ("Accepted", "Replied", "They reached out") and o["status"] != show:
            return False
        q = query.lower().strip()
        return not q or q in o["name"].lower() or q in (o.get("company") or "").lower()
    shown = sorted([o for o in items if keep(o)], key=lambda o: o["date_sent"], reverse=True)
    st.caption(f"{len(shown)} people")

    for o in shown:
        title = " | ".join(x for x in [o.get("recruiter_title"), o.get("company")] if x)
        head = f"{STATUS_ICON.get(o['status'], '')} {o['name']}" + (f"  ({title})" if title else "") + f"  - {o['status']}"
        with st.expander(head):
            d1, d2, d3 = st.columns(3)
            d1.markdown(f"**{'They contacted you' if o.get('direction') == 'Inbound' else 'Sent'}:** {o['date_sent']}  \n**Via:** {o['channel']}")
            d2.markdown(f"**Accepted:** {o.get('accepted_on') or '-'}  \n**Replied:** {o.get('replied_on') or '-'}")
            d3.markdown(f"**Role:** {o.get('role') or '-'}  \n**Company:** {o.get('company') or '-'}")
            if o.get("message"):
                st.markdown("**Your message:**")
                st.info(o["message"])
            if o.get("reply"):
                st.markdown("**Their latest message:**")
                st.success(o["reply"])
            if o.get("notes"):
                st.caption(f"Notes: {o['notes']}")
            st.caption("Timeline: " + " > ".join(f"{h['status']} ({h['date']})" for h in o.get("history", [])))
            b1, b2, b3 = st.columns([2, 2, 2])
            if o.get("profile_url"):
                b1.link_button("Open LinkedIn profile", o["profile_url"])
            new_status = b2.selectbox("Status", OUTREACH_STATUSES, index=OUTREACH_STATUSES.index(o["status"])
                                      if o["status"] in OUTREACH_STATUSES else 0, key=f"ost{o['id']}",
                                      label_visibility="collapsed")
            if b3.button("Save status", key=f"osave{o['id']}") and new_status != o["status"]:
                flash(update_outreach(o["id"], status=new_status))
                st.rerun()

    if any(not o.get("company") for o in items):
        if st.button("✨ Fill in missing companies and roles with AI"):
            start_task("rec:fill", "Filling in companies and roles",
                       "Call list_outreach. For every entry with no company, work out the company and job role from "
                       "the note text and call update_outreach with them. Skip any you can't tell. Reply with a "
                       "one-line summary.")
            st.rerun()
    task_box("rec:fill")


def contacts_view(data):
    contacts = data.get("contacts", [])
    if not contacts:
        st.info("Import your LinkedIn data (last tab) to see your recruiter connections here, with their titles and companies.")
        return
    messaged = {o["name"].lower(): o for o in data["outreach"]}
    hiring_companies = {h["company"].lower() for h in data.get("hiring", [])}
    rows = [{"Name": c["name"], "Title": c["title"], "Company": c["company"], "Connected": c["connected_on"],
             "Messaged": "✅ " + messaged[c["name"].lower()]["status"] if c["name"].lower() in messaged else "Not yet",
             "Hiring now": "🔥" if c["company"].lower() in hiring_companies else "",
             "Profile": c["profile_url"]} for c in sorted(contacts, key=lambda c: c["connected_on"], reverse=True)]
    st.caption(f"{len(rows)} recruiters and talent people in your LinkedIn network")
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True,
                 column_config={"Profile": st.column_config.LinkColumn("Profile")})


def hiring_view(data):
    st.markdown("Manu Agent checks your recruiters' companies for **open roles** and looks for their **public #hiring posts**.")
    companies = sorted({c["company"] for c in data.get("contacts", []) if c["company"]}
                       | {o["company"] for o in data["outreach"] if o.get("company")})
    if not companies:
        st.info("First import your LinkedIn data or log some recruiter notes, so Manu Agent knows which companies to check.")
        return
    picked = st.multiselect("Companies to check", companies, default=companies[:8],
                            help="Fewer companies = faster and cheaper (each search uses a little API credit).")
    if st.button("🔥 Find who's hiring now", type="primary", disabled=is_running("rec:hiring")) and picked:
        prompt = ("Find who is actively hiring. Call list_recruiter_contacts first. Then for each of these companies: "
                  + ", ".join(picked) + ". Search the web for roles posted in the last 14 days (prioritize Data "
                  "Engineer and AI Data Engineer roles, but include other roles matching my interests) and for public "
                  "LinkedIn #hiring posts by my recruiter contacts there. Then call save_hiring_signals with every real "
                  "finding (include the recruiter's name when they work at that company, and a one-line next step). "
                  "Finish with a short summary of the best opportunities and who to message.")
        start_task("rec:hiring", "Finding who's hiring now", prompt, web=True,
                   max_searches=min(4 + 2 * len(picked), 20))
        st.rerun()
    task_box("rec:hiring")

    signals = data.get("hiring", [])
    if data.get("hiring_updated"):
        st.caption(f"Last checked: {data['hiring_updated']}")
    contacts_by_company = {}
    for c in data.get("contacts", []):
        contacts_by_company.setdefault(c["company"].lower(), []).append(c)

    def render(rows, key):
        for i, h in enumerate(rows):
            with st.container(border=True):
                st.markdown(f"**{h['role']}** at **{h['company']}**")
                st.caption(" | ".join(x for x in [h.get("location"), h.get("posted") and f"posted {h['posted']}", h.get("source")] if x))
                people = [h["recruiter"]] if h.get("recruiter") else [c["name"] for c in contacts_by_company.get(h["company"].lower(), [])]
                if people:
                    st.write("👤 Your recruiter contact(s): " + ", ".join(people))
                if h.get("note"):
                    st.write(h["note"])
                c1, c2 = st.columns(2)
                if h.get("link"):
                    c1.link_button("Open posting", h["link"])
                if c2.button("Save to my applications", key=f"hire{key}{i}"):
                    add_application(h["company"], h["role"], "Data Engineer" if is_data_role(h["role"]) else "Other",
                                    status="Saved", job_link=h.get("link", ""), location=h.get("location", ""),
                                    notes=f"Hiring now. Recruiter: {', '.join(people) or '-'}")
                    flash(f"Saved {h['role']} at {h['company']} to Applications.")
                    st.rerun()
    if signals:
        role_sections(signals, render)


def log_view(data):
    apps = data["applications"]
    app_labels = {"(none)": 0} | {f"#{a['id']} {a['role']} @ {a['company']}": a["id"] for a in apps}
    with st.form("log_note", clear_on_submit=True):
        c1, c2 = st.columns(2)
        name = c1.text_input("Recruiter's name")
        company = c2.text_input("Company")
        c3, c4 = st.columns(2)
        title = c3.text_input("Their title (optional)", placeholder="Technical Recruiter")
        channel = c4.selectbox("Sent via", CHANNELS)
        c5, c6 = st.columns(2)
        sent = c5.date_input("Date sent")
        linked = c6.selectbox("About this application (optional)", list(app_labels))
        profile = st.text_input("LinkedIn profile link (optional)")
        message = st.text_area("Your note (optional)", height=100)
        if st.form_submit_button("Save", type="primary") and name:
            flash(log_outreach(name, company, message=message, date_sent=sent.isoformat(), channel=channel,
                               profile_url=profile, recruiter_title=title, app_id=app_labels[linked]))
            st.rerun()
    st.caption("Tip: you can also just tell Manu Agent in Chat, and it can write the note for you too.")


def import_view():
    st.markdown("Import everything from **LinkedIn's official data download**: your sent notes and messages, "
                "replies, who accepted your requests, and your recruiter connections with their titles and companies.")
    st.markdown("**Get your LinkedIn data** (LinkedIn emails it to you, usually within 10-30 minutes):\n"
                "1. On LinkedIn, click **Me**, then **Settings & Privacy**, then **Data privacy**.\n"
                "2. Click **Get a copy of your data**.\n"
                "3. Choose **Download larger data archive** (it includes connections and messages).\n"
                "4. Click **Request archive**. LinkedIn emails you when it's ready (up to 24 hours). "
                "Download the ZIP (don't unzip it) and upload it here.")
    c1, c2 = st.columns(2)
    days = c1.selectbox("Import messages from the last", [7, 30, 90, 365], index=2, format_func=lambda d: f"{d} days")
    my_name = c2.text_input("Your name exactly as on LinkedIn", placeholder="Manasa Varala",
                            help="Helps Manu Agent tell your messages apart from theirs.")
    f = st.file_uploader("LinkedIn ZIP file", type=["zip", "csv"])
    if f and st.button("Import from LinkedIn", type="primary"):
        try:
            with st.spinner("Reading your LinkedIn data..."):
                flash(import_linkedin_export(f.getvalue(), f.name, days, my_name))
            st.rerun()
        except (ValueError, KeyError, zipfile.BadZipFile) as e:
            st.error(str(e))
    st.caption("Your LinkedIn data stays on your Mac in the private data folder. Only notes you ask about are sent to the AI. "
               "New accepts and replies are also picked up automatically by Email sync.")




def _shorten_if_needed(t):
    """Runs in the background: if a connection note is too long, ask once more for a shorter one."""
    limit = t.meta.get("limit") or 0
    if t.status == "done" and limit and len(t.result) > limit:
        shorter = core.run_turn(core.get_client(), [], f"Shorten this to under {limit - 20} characters, keeping it "
                                                       f"natural. Reply with only the message:\n\n{t.result}")
        if shorter:
            t.text = shorter


NOTE_TYPES = {"LinkedIn connection note (max 300 characters)": 300, "LinkedIn message": 0, "LinkedIn InMail": 0,
              "Email": 0}


def writer_view(data):
    st.markdown("Manu Agent writes a short, personal message for a recruiter about a specific job.")
    people = sorted({c["name"]: c for c in data.get("contacts", [])}.items())
    names = ["(type a new person)"] + [n for n, _ in people] + sorted(
        {o["name"] for o in data["outreach"]} - {n for n, _ in people})
    c1, c2 = st.columns(2)
    who = c1.selectbox("Who", names, key="w_who")
    contact = dict(people).get(who, {})
    name = c2.text_input("Name", value="" if who.startswith("(") else who, key=f"w_name{who}")
    c3, c4 = st.columns(2)
    company = c3.text_input("Company", value=contact.get("company", ""), key=f"w_co{who}")
    title = c4.text_input("Their title (optional)", value=contact.get("title", ""), key=f"w_ti{who}")
    apps = data["applications"]
    job_labels = {"(no specific job)": None} | {f"#{a['id']} {a['role']} @ {a['company']}": a for a in apps}
    job_pick = st.selectbox("About this job (optional)", list(job_labels), key="w_job")
    job = job_labels[job_pick]
    kind = st.selectbox("Type", list(NOTE_TYPES), key="w_kind")
    extra = st.text_input("Anything to mention? (optional)", key="w_extra",
                          placeholder="e.g. I already applied on Monday; we both studied at UNT")
    limit = NOTE_TYPES[kind]
    if st.button("✍️ Write it", type="primary", disabled=is_running("rec:writer")) and name:
        job_text = f"the {job['role']} role at {job['company']} (status: {job['status']})" if job else "roles at their company"
        prompt = (f"Write a {kind} to {name}" + (f", {title}" if title else "") + (f" at {company}" if company else "")
                  + f", about {job_text}. Use my resume (get_resume) and memory: only real facts. Sound like a "
                  "real person: warm, specific, confident, no clichés, one clear ask. "
                  + (f"It MUST be under {limit - 20} characters including spaces. " if limit else "Under 120 words. ")
                  + (f"Also mention: {extra}. " if extra else "")
                  + "Reply with ONLY the message text (for an email, start with 'Subject: ...').")
        st.session_state.pop("w_draft", None)
        storage.ui_set(writer_draft=None)
        start_task("rec:writer", f"Writing a message to {name}", prompt, on_done=_shorten_if_needed,
                   meta={"name": name, "company": company, "title": title, "kind": kind, "limit": limit,
                         "app_id": job["id"] if job else 0, "role": job["role"] if job else ""})
        st.rerun()
    t = tasks.get("rec:writer")
    if t is not None and t.running:
        task_box("rec:writer")
    elif t is not None and t.status == "error":
        task_box("rec:writer")
    elif t is not None and t.result and "w_draft" not in st.session_state:
        st.session_state.w_draft = dict(t.meta, text=t.result.strip().strip('"'))
        storage.ui_set(writer_draft=st.session_state.w_draft)
        st.session_state.pop("w_text", None)
        tasks.clear("rec:writer")
    if "w_draft" not in st.session_state and storage.ui_get("writer_draft"):  # refresh: keep the draft
        st.session_state.w_draft = storage.ui_get("writer_draft")
    draft = st.session_state.get("w_draft")
    if draft:
        text = st.text_area("Your message (you can edit it)", value=draft["text"], height=160, key="w_text",
                            on_change=lambda: storage.ui_set(writer_draft=dict(st.session_state.w_draft,
                                                                               text=st.session_state.w_text)))
        n = len(text)
        lim = NOTE_TYPES[draft["kind"]]
        if lim:
            (st.caption if n <= lim else st.error)(f"{n} / {lim} characters")
        else:
            st.caption(f"{n} characters")
        st.caption("Copy it (select + Cmd+C), paste it on LinkedIn or in your email, and send it. Then:")
        if st.button("✅ I sent it - log it"):
            channel = {"LinkedIn connection note (max 300 characters)": "LinkedIn note",
                       "LinkedIn message": "LinkedIn message", "LinkedIn InMail": "LinkedIn InMail",
                       "Email": "Email"}[draft["kind"]]
            flash(log_outreach(draft["name"], draft["company"], role=draft["role"], message=text, channel=channel,
                               recruiter_title=draft["title"], app_id=draft["app_id"]))
            st.session_state.pop("w_draft", None)
            storage.ui_set(writer_draft=None)
            st.rerun()
