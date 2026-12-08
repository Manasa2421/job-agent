"""📋 Applications: this week, all applications, apply helper (documents + follow-ups), email sync."""
import os
from datetime import date, timedelta
from urllib.parse import quote

import pandas as pd
import streamlit as st

import storage
from tools.applications import STATUSES, update_application
from tools.email_sync import connect_email, disconnect_email, email_configured
from tools.roles import ALL_SECTION, DATA_SECTION, is_data_role
from views.common import download_buttons, flash, run_ai, show_flash


def applications_page():
    st.header("📋 Applications")
    show_flash()
    tab_week, tab_all, tab_apply, tab_email = st.tabs(
        ["📆 This week", "📋 All applications", "✍️ Apply helper", "📧 Email sync"])
    apps = storage.load()["applications"]
    with tab_week:
        week_view(apps)
    with tab_all:
        all_view(apps)
    with tab_apply:
        apply_helper(apps)
    with tab_email:
        email_view()


def week_view(apps):
    today = date.today()
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    cutoff = days[0].isoformat()
    week = sorted([a for a in apps if (a.get("date_applied") or "") >= cutoff],
                  key=lambda a: a["date_applied"], reverse=True)
    updated = [a for a in apps if a.get("last_updated", "") >= cutoff and a not in week]

    c1, c2, c3 = st.columns(3)
    c1.metric("Applied in the last 7 days", len(week))
    c2.metric("Interviews in progress", sum(1 for a in apps if a["status"] == "Interviewing"))
    c3.metric("Other updates this week", len(updated))

    chart = pd.DataFrame({"Applications": [sum(1 for a in week if a["date_applied"][:10] == d.isoformat())
                                           for d in days]}, index=[d.strftime("%m/%d %a") for d in days])
    st.bar_chart(chart)

    if not week:
        st.info("No applications in the last 7 days yet. Connect your email in the Email sync tab and "
                "Manu Agent will find them for you.")
        return
    rows = [{"Date": a["date_applied"], "Company": a["company"], "Role": a["role"], "Interest": a["interest"],
             "Status": a["status"],
             "Source": "📧 Email" if "Auto-added from email" in (a.get("notes") or "") else "Manual",
             "Job link": a.get("job_link", "")} for a in week]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True,
                 column_config={"Job link": st.column_config.LinkColumn("Job link")})


def all_view(apps):
    if not apps:
        st.info("No applications yet. Connect email (Email sync tab), save one from Job updates, or tell "
                "Manu Agent in Chat: \"I applied to [role] at [company]\".")
        return
    df = pd.DataFrame(apps)
    counts = df["status"].value_counts()
    for col, (status, n) in zip(st.columns(len(counts)), counts.items()):
        col.metric(status, n)

    f1, f2 = st.columns(2)
    section = f1.radio("Section", [DATA_SECTION, ALL_SECTION], index=1, horizontal=True)
    choice = f2.selectbox("Interest area", ["All"] + sorted(df["interest"].unique().tolist()))
    view = df if choice == "All" else df[df["interest"] == choice]
    if section == DATA_SECTION:
        view = view[view["role"].apply(is_data_role)]
    show = ["id", "company", "role", "interest", "status", "ats_score", "date_applied", "job_link", "notes"]
    st.dataframe(view[[c for c in show if c in view.columns]], width="stretch", hide_index=True,
                 column_config={"job_link": st.column_config.LinkColumn("Job link"),
                                "ats_score": st.column_config.NumberColumn("ATS %")})

    st.subheader("Update a status")
    labels = {f"#{a['id']} {a['role']} @ {a['company']} ({a['status']})": a["id"] for a in apps}
    s1, s2, s3 = st.columns([3, 2, 1])
    picked = s1.selectbox("Application", list(labels), key="status_app")
    new_status = s2.selectbox("New status", STATUSES)
    if s3.button("Update", width="stretch"):
        flash(update_application(labels[picked], status=new_status))
        st.rerun()


def _save_prep(app_id: int, key: str, text: str):
    with storage.locked():
        data = storage.load()
        for a in data["applications"]:
            if a["id"] == app_id:
                a[key] = text
        storage.save(data)


def apply_helper(apps):
    st.caption("Manu Agent prepares everything. You open the job page, upload the files, and click Submit yourself.")
    if not apps:
        st.info("Save a job first (from Job updates or Chat), then come back here.")
        return
    order = sorted(apps, key=lambda a: (a["status"] != "Saved", -a["id"]))
    labels = {f"#{a['id']} {a['role']} @ {a['company']} ({a['status']})": a["id"] for a in order}
    app_id = labels[st.selectbox("Choose a job", list(labels))]
    app = next(a for a in apps if a["id"] == app_id)
    job = f"application #{app_id}: {app['role']} at {app['company']}"

    jd = st.text_area("Job description", value=app.get("job_description", ""), height=180, key=f"jd{app_id}",
                      placeholder="Paste the job description here so Manu Agent can tailor everything.")
    need_jd = "Paste the job description first."

    st.markdown("**1. Check and prepare**")
    if st.button("🧾 ATS check + application answers", type="primary", width="stretch"):
        if not jd.strip():
            st.warning(need_jd)
        else:
            update_application(app_id, job_description=jd)
            kit = run_ai(
                f"Prepare my {job}.\n\nJob description:\n{jd}\n\nPlease: 1) run the ATS check and store the score "
                f"with app_id {app_id}; 2) tell me exactly what to change in my resume, or say to keep it the same "
                "if it's a strong match (never invent experience; flag anything I must confirm); 3) give short "
                "answers to: Tell us about yourself, Why this company, Why this role. Use clear headings.",
                spinner="Checking your resume and preparing answers...")
            if kit:
                _save_prep(app_id, "prep", kit)
                flash("Your ATS check and answers are ready below.")
                st.rerun()

    st.markdown("**2. Create documents (Word + PDF)**")
    c1, c2 = st.columns(2)
    if c1.button("📄 Tailored resume", width="stretch"):
        if not jd.strip():
            st.warning(need_jd)
        else:
            update_application(app_id, job_description=jd)
            done = run_ai(f"Create a tailored resume document for my {job} (app_id {app_id}). Call get_resume "
                          f"first and use only my real experience.\n\nJob description:\n{jd}",
                          spinner="Writing your tailored resume (about 1 minute)...")
            if done:
                flash("Your tailored resume is ready. Download it below, and read it once before uploading.")
                st.rerun()
    if c2.button("✉️ Cover letter", width="stretch"):
        if not jd.strip():
            st.warning(need_jd)
        else:
            update_application(app_id, job_description=jd)
            done = run_ai(f"Create a cover letter document for my {job} (app_id {app_id}). Call get_resume first "
                          f"and use only real facts.\n\nJob description:\n{jd}",
                          spinner="Writing your cover letter...")
            if done:
                flash("Your cover letter is ready. Download it below.")
                st.rerun()

    docs = [d for d in storage.load()["documents"] if d.get("app_id") == app_id]
    for d in sorted(docs, key=lambda d: d["created"], reverse=True):
        st.caption(f"📄 {d['title']} · {d['created']}")
        download_buttons(d, f"app{app_id}")

    st.markdown("**3. Apply**")
    c1, c2 = st.columns(2)
    if app.get("job_link"):
        c1.link_button("🔗 Open job page", app["job_link"], width="stretch")
    else:
        c1.caption("No job link saved for this job.")
    if app["status"] in ("Saved",):
        if c2.button("✅ I applied", width="stretch"):
            flash(update_application(app_id, status="Applied"))
            st.rerun()
    else:
        c2.caption(f"Status: {app['status']}")

    if app["status"] == "Applied":
        st.markdown("**4. Follow up**")
        if st.button("📧 Write a follow-up email", width="stretch"):
            draft = run_ai(
                f"Write a short, polite follow-up email for my {job}, applied on {app.get('date_applied')}. "
                "Under 120 words, friendly and specific, using only real facts. Format exactly:\n"
                "Subject: <subject line>\n\n<email body>", spinner="Writing your follow-up email...")
            if draft:
                _save_prep(app_id, "followup", draft)
                st.rerun()
        if app.get("followup"):
            draft = app["followup"].strip()
            subject, body = "", draft
            if draft.lower().startswith("subject:"):
                first, _, rest = draft.partition("\n")
                subject, body = first.split(":", 1)[1].strip(), rest.strip()
            subject = st.text_input("Subject", value=subject, key=f"fus{app_id}")
            body = st.text_area("Email", value=body, height=220, key=f"fub{app_id}")
            e1, e2 = st.columns(2)
            e1.link_button("Open in Mail", f"mailto:?subject={quote(subject)}&body={quote(body)}", width="stretch")
            if e2.button("I sent it", width="stretch"):
                update_application(app_id, notes=f"Follow-up email sent {storage.today()}")
                flash("Noted that you sent a follow-up.")
                st.rerun()

    if app.get("prep"):
        with st.expander("🧾 ATS check and application answers", expanded=True):
            st.markdown(app["prep"])


def email_view():
    data = storage.load()
    if not email_configured():
        st.markdown("#### Let Manu Agent track your applications automatically")
        st.write("When you apply, companies send a confirmation email. Manu Agent reads those emails "
                 "(read-only, it never sends or deletes anything) and adds the jobs here for you. "
                 "It also notices rejections and interview invites and updates the status.")
        st.markdown("**Setup (one time):**\n"
                    "1. Open **myaccount.google.com/apppasswords** (turn on 2-Step Verification first if asked).\n"
                    "2. Name it `Manu Agent` and click **Create**.\n"
                    "3. Copy the 16-letter password and paste it below.")
        with st.form("connect_email"):
            address = st.text_input("Gmail address", placeholder="you@gmail.com")
            password = st.text_input("App Password", type="password", placeholder="abcd efgh ijkl mnop")
            if st.form_submit_button("Connect email", type="primary"):
                ok, msg = connect_email(address, password)
                if ok:
                    flash(msg + " Click Check my email now to scan the last 7 days.")
                    st.rerun()
                else:
                    st.error(msg)
        st.caption("Your App Password is saved only in the private .env file on your Mac, never on GitHub.")
        return

    st.success(f"📧 Connected to {os.getenv('GMAIL_ADDRESS')}")
    st.caption(f"Last checked: {data.get('last_email_sync') or 'never'} · Manu Agent checks automatically every "
               "6 hours in the background (turn this off in ⚙️ Settings).")
    if data.get("last_email_summary"):
        with st.expander(f"Latest result ({data.get('last_email_summary_at', '')})"):
            st.markdown(data["last_email_summary"])
    c1, c2 = st.columns(2)
    days = c1.selectbox("Check emails from the last", [7, 14, 30], format_func=lambda d: f"{d} days")
    if c2.button("📥 Check my email now", type="primary", width="stretch"):
        summary = run_ai(f"Sync my job applications from my email for the last {days} days "
                         f"(call sync_job_emails with days={days}). Reply with a short summary.",
                         spinner="Reading your job emails and updating your tracker...")
        if summary:
            with storage.locked():
                d = storage.load()
                d["last_email_summary"], d["last_email_summary_at"] = summary, storage.now()
                storage.save(d)
            st.rerun()
    if st.button("Disconnect email"):
        flash(disconnect_email())
        st.rerun()
