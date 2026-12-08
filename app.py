"""Manu Agent - your personal AI assistant app, in your browser (http://localhost:8501).
It runs in the background after Install-Manu-Agent.command. Each page lives in the views/ folder."""
import streamlit as st

import storage
from tools.resume_ats import load_resume
from views.applications import applications_page
from views.chat import chat_page, sidebar_chat_list
from views.common import client, goto, key_days_left
from views.documents import documents_page
from views.insights import insights_page
from views.interview import interview_page
from views.jobs import jobs_page
from views.planner import daily_page, memory_page, reminders_page, wishlist_page
from views.recruiters import recruiters_page
from views.settings import settings_page

st.set_page_config(page_title="Manu Agent", page_icon="🤖", layout="wide")

PAGES = {
    "💬 Chat": None,
    "📰 Job updates": jobs_page,
    "📋 Applications": applications_page,
    "🤝 Recruiters": recruiters_page,
    "🎤 Interview prep": interview_page,
    "📊 Insights": insights_page,
    "📁 Documents": documents_page,
    "⭐ Wishlist": wishlist_page,
    "🔔 Reminders": reminders_page,
    "📅 Daily update": daily_page,
    "🧠 Memory": memory_page,
    "⚙️ Settings": settings_page,
}

if "goto" in st.session_state:
    st.session_state.page = st.session_state.pop("goto")
if st.session_state.get("page") not in PAGES:
    st.session_state.page = "💬 Chat"

# ---------- Sidebar ----------
with st.sidebar:
    st.title("🤖 Manu Agent")
    page = st.radio("Go to", list(PAGES), key="page", label_visibility="collapsed")
    st.divider()
    web = st.toggle("🌐 Web search in chat", value=False,
                    help="Lets Manu Agent search the internet for jobs, companies and current info.")
    with st.expander("📄 Resume"):
        if storage.RESUME_FILE.exists():
            words = len(storage.RESUME_FILE.read_text(encoding="utf-8").split())
            st.caption(f"Resume loaded ({words} words). Upload a new one to replace it.")
        else:
            st.caption("No resume yet. Upload one to run ATS checks.")
        uploaded = st.file_uploader("Upload resume", type=["pdf", "docx", "txt"], label_visibility="collapsed")
        if uploaded and st.button("Use this resume", width="stretch"):
            storage.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
            path = storage.UPLOADS_DIR / uploaded.name
            path.write_bytes(uploaded.getvalue())
            st.success(load_resume(str(path)))
    if page == "💬 Chat":
        st.divider()
        sidebar_chat_list()

# ---------- Warnings shown on every page ----------
left = key_days_left()
if client() is None or (left is not None and left <= 7):
    if client() is None:
        text = "🔑 No working Claude API key. Add one in Settings (takes one minute)."
    elif left < 0:
        text = "🔑 Your Claude API key has expired. Paste a new one in Settings."
    else:
        text = f"🔑 Your Claude API key expires in {left} day(s) ({storage.settings()['key_expires']}). Create a new one."
    c1, c2 = st.columns([5, 1])
    c1.warning(text)
    if page != "⚙️ Settings" and c2.button("Open Settings", width="stretch"):
        goto("⚙️ Settings")

# ---------- Page ----------
if page == "💬 Chat":
    chat_page(web)
else:
    PAGES[page]()
