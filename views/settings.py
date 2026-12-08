"""⚙️ Settings: API key (no Terminal needed), AI model, job alerts, notifications, visa, email."""
import os
import subprocess
from datetime import date, time

import streamlit as st

import core
import storage
from scheduler import notify
from views.common import flash, key_days_left, reset_client, show_flash


def _helper_running() -> bool:
    try:
        r = subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/com.manu.scheduler"],
                           capture_output=True, timeout=10)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _time(value: str, default: str) -> time:
    try:
        h, m = (int(x) for x in (value or default).split(":"))
        return time(h, m)
    except ValueError:
        h, m = (int(x) for x in default.split(":"))
        return time(h, m)


def settings_page():
    st.header("⚙️ Settings")
    show_flash()
    data = storage.load()
    s = data["settings"]

    # ----- API key -----
    st.subheader("🔑 Claude API key")
    left = key_days_left()
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if key:
        msg = f"Key saved (starts with `{key[:14]}`)."
        if left is not None:
            msg += (f" It expires on **{s['key_expires']}**" +
                    (" (**expired**)." if left < 0 else f" (in {left} days)."))
        (st.warning if left is not None and left <= 7 else st.success)(msg)
    else:
        st.error("No API key saved yet.")
    with st.expander("Paste a new key", expanded=not key or (left is not None and left <= 7)):
        st.markdown("1. Go to **platform.claude.com**, then **API keys**, then **+ Create key**.\n"
                    "2. Choose **Somewhere else**, workspace **Default**, and the longest expiration.\n"
                    "3. Click **Copy**, paste it below **once**, and enter the expiry date it showed.")
        with st.form("new_key", clear_on_submit=True):
            new_key = st.text_input("New API key", type="password", placeholder="sk-ant-...")
            expires = st.date_input("Expires on", value=None, min_value=date.today(),
                                    help="Shown in the Expires column on the API keys page. Leave empty if Never.")
            if st.form_submit_button("Save and test key", type="primary"):
                cleaned = storage.clean_key(new_key)
                if not cleaned.startswith("sk-ant-"):
                    st.error("That doesn't look like a Claude key. It should start with sk-ant-.")
                else:
                    with st.spinner("Testing the key..."):
                        ok, info = core.test_key(cleaned)
                    if ok:
                        storage.write_env({"ANTHROPIC_API_KEY": cleaned})
                        storage.update_settings(key_expires=expires.isoformat() if expires else "")
                        reset_client()
                        flash("✅ New key saved and working. Manu Agent is ready.")
                        st.rerun()
                    else:
                        st.error(info)

    # ----- Model -----
    st.subheader("🧠 AI model")
    models = list(core.MODELS)
    current = s.get("model") if s.get("model") in models else core.DEFAULT_MODEL
    model = st.selectbox("Model", models, index=models.index(current), format_func=lambda m: core.MODELS[m])
    if model != current:
        storage.update_settings(model=model)
        flash(f"Now using {core.MODELS[model]}.")
        st.rerun()

    # ----- Job alerts -----
    st.subheader("🆕 Daily job alerts")
    st.caption("Every morning Manu Agent searches the web for new jobs (Data Engineer and AI Data Engineer first, "
               "then your other interests) and scores them against your resume. Each search uses a little API "
               "credit (a few cents a day).")
    with st.form("alerts"):
        on = st.toggle("Daily job alerts on", value=s.get("job_alerts", True))
        c1, c2 = st.columns(2)
        at = c1.time_input("Search after", value=_time(s.get("job_alert_time"), "07:30"))
        where = c2.text_input("Location", value=s.get("job_location", ""), placeholder="Dallas, TX")
        visa = st.toggle("I need visa sponsorship (H-1B / OPT)", value=s.get("needs_sponsorship", False),
                         help="Manu Agent will point out what each posting says about sponsorship.")
        if st.form_submit_button("Save job alert settings"):
            storage.update_settings(job_alerts=on, job_alert_time=at.strftime("%H:%M"), job_location=where,
                                    needs_sponsorship=visa)
            flash("Job alert settings saved.")
            st.rerun()

    # ----- Notifications -----
    st.subheader("🔔 Morning pop-up on your Mac")
    with st.form("notify"):
        on = st.toggle("Morning pop-up on", value=s.get("notifications", True))
        at = st.time_input("Show it after", value=_time(s.get("notify_time"), "08:30"))
        if st.form_submit_button("Save pop-up settings"):
            storage.update_settings(notifications=on, notify_time=at.strftime("%H:%M"))
            flash("Pop-up settings saved.")
            st.rerun()
    if st.button("Send me a test pop-up"):
        notify("Manu Agent", "This is how your morning update will look.")
        st.caption("If nothing appeared: open System Settings > Notifications > Script Editor and allow "
                   "notifications.")

    # ----- Email -----
    st.subheader("📧 Email check")
    auto = st.toggle("Check Gmail automatically every 6 hours (in the background)",
                     value=s.get("auto_email_sync", True))
    if auto != s.get("auto_email_sync", True):
        storage.update_settings(auto_email_sync=auto)
        st.rerun()
    st.caption("Connect or disconnect Gmail in 📋 Applications > 📧 Email sync.")

    # ----- Background helper -----
    st.subheader("⏱️ Background helper")
    sched = data["scheduler"]
    running = _helper_running()
    (st.success if running else st.warning)(
        "The background helper is running." if running else
        "The background helper isn't running. Double-click Restart-Manu-Agent.command in your manu-agent folder.")
    st.caption(f"Last email check: {data.get('last_email_sync') or 'never'} · Last job search: "
               f"{sched.get('last_job_alert', 'never')} · Last pop-up: {sched.get('last_notify', 'never')}")
