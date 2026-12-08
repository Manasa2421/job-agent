"""Manu Agent - your personal AI assistant app, in your browser (http://localhost:8501).
It runs in the background after Install-Manu-Agent.command. Each page lives in the views/ folder.
AI work runs in background tasks (tasks.py), so it keeps going when you switch pages."""
import streamlit as st

import storage
import tasks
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

CSS = """
<style>
/* ---------- Sidebar navigation: clean list instead of round radio buttons ---------- */
[data-testid="stSidebar"] [data-testid="stRadioOption"] { width: 100%; padding: 0.38rem 0.65rem; margin: 0 0 1px 0;
  border-radius: 0.6rem; cursor: pointer; }
[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover { background: rgba(127,127,127,0.12); }
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] { background: rgba(127,127,127,0.2); }
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p { font-weight: 600; }
[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:first-child { display: none; }
[data-testid="stSidebar"] [data-testid="stRadio"] > div, [data-testid="stSidebar"] [role="radiogroup"] { width: 100%;
  align-items: stretch; }
[data-testid="stSidebar"] [data-testid="stRadioOption"] { display: flex; }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 0.4rem; }
[data-testid="stSidebar"] .stButton button > div { justify-content: flex-start; width: 100%; }
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"] > div { justify-content: center; }
[data-testid="stSidebar"] .stButton button p { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-tertiary"] { padding: 0.3rem 0.65rem;
  border-radius: 0.6rem; width: 100%; }
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-tertiary"]:hover { background: rgba(127,127,127,0.12); }
.manu-brand { font-family: ui-serif, Georgia, "Times New Roman", serif; font-size: 1.45rem; font-weight: 600;
  margin: 0 0 0.6rem 0.2rem; }

/* ---------- Chat: user messages as bubbles on the right, replies as clean text ---------- */
[data-testid="stChatMessage"] { background: transparent; padding: 0.4rem 0; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { flex-direction: row-reverse;
  margin-left: auto; width: fit-content; max-width: 85%; background: rgba(127,127,127,0.13);
  border-radius: 1.1rem; padding: 0.55rem 1rem; }
[data-testid="stChatMessageAvatarUser"] { display: none; }
[data-testid="stChatMessageContent"] p { line-height: 1.65; }
.manu-hello { font-family: ui-serif, Georgia, "Times New Roman", serif; font-size: 2.3rem; text-align: center;
  margin-top: 10vh; }
.manu-sub { text-align: center; opacity: 0.65; font-size: 1.05rem; margin-bottom: 1.6rem; }
.manu-title { font-weight: 600; opacity: 0.8; margin-bottom: 0.4rem; }
[data-testid="stChatInput"] { border-radius: 1.2rem; }
[data-testid="stToast"] { border-radius: 0.9rem; }
</style>
"""
CHAT_WIDTH = """
<style>
.stMainBlockContainer, [data-testid="stBottomBlockContainer"] { max-width: 52rem; margin: 0 auto; }
</style>
"""

if "goto" in st.session_state:
    st.session_state.page = st.session_state.pop("goto")
if st.session_state.get("page") not in PAGES:
    st.session_state.page = "💬 Chat"
st.markdown(CSS, unsafe_allow_html=True)


@st.fragment(run_every=2)
def activity_panel():
    """Sidebar: what Manu is working on right now; a toast when something finishes."""
    seen_running = st.session_state.setdefault("seen_running", set())
    toasted = st.session_state.setdefault("toasted", set())
    items = tasks.recent(900)
    for t in items:
        if t.running:
            seen_running.add(t.key + str(t.started))
        elif t.key + str(t.started) in seen_running and t.key + str(t.started) not in toasted:
            toasted.add(t.key + str(t.started))
            if t.status == "error":
                st.toast(f"{t.title}: something went wrong", icon="⚠️")
            elif t.status == "done":
                st.toast(f"Done: {t.title}", icon="✅")
    running = [t for t in items if t.running]
    if running:
        st.caption("Working on")
        for t in running:
            st.markdown(f"⏳ {t.title}" + (f"  \n<small>{t.tool}...</small>" if t.tool else ""),
                        unsafe_allow_html=True)


# ---------- Sidebar ----------
with st.sidebar:
    st.markdown("<div class='manu-brand'>🤖 Manu Agent</div>", unsafe_allow_html=True)
    if st.button("✏️ New chat", width="stretch", key="newchat_top", type="primary"):
        st.session_state.chat_id = None
        goto("💬 Chat")
    page = st.radio("Go to", list(PAGES), key="page", label_visibility="collapsed")
    activity_panel()
    if page == "💬 Chat":
        st.divider()
        sidebar_chat_list()
    st.divider()
    web = st.toggle("🌐 Web search in chat", key="web_search",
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
    st.markdown(CHAT_WIDTH, unsafe_allow_html=True)
    chat_page(web)
else:
    PAGES[page]()
