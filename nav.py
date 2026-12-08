"""All pages, each with its own web address (so refresh and the browser's Back button work, like Claude)."""
import streamlit as st

from views.applications import applications_page
from views.chat import chat_page
from views.documents import documents_page
from views.insights import insights_page
from views.interview import interview_page
from views.jobs import jobs_page
from views.planner import daily_page, memory_page, reminders_page, wishlist_page
from views.recruiters import recruiters_page
from views.settings import settings_page


def _chat():
    chat_page(st.session_state.get("web_search", False))


# label -> (function, title, icon, address)
_SPEC = {
    "💬 Chat": (_chat, "Chat", "💬", "chat"),
    "📰 Job updates": (jobs_page, "Job updates", "📰", "jobs"),
    "📋 Applications": (applications_page, "Applications", "📋", "applications"),
    "🤝 Recruiters": (recruiters_page, "Recruiters", "🤝", "recruiters"),
    "🎤 Interview prep": (interview_page, "Interview prep", "🎤", "interview"),
    "📊 Insights": (insights_page, "Insights", "📊", "insights"),
    "📁 Documents": (documents_page, "Documents", "📁", "documents"),
    "⭐ Wishlist": (wishlist_page, "Wishlist", "⭐", "wishlist"),
    "🔔 Reminders": (reminders_page, "Reminders", "🔔", "reminders"),
    "📅 Daily update": (daily_page, "Daily update", "📅", "daily"),
    "🧠 Memory": (memory_page, "Memory", "🧠", "memory"),
    "⚙️ Settings": (settings_page, "Settings", "⚙️", "settings"),
}


def build(default_label: str = "💬 Chat") -> dict:
    """Creates the page objects (once per run). Returns {label: st.Page}."""
    pages = {}
    for label, (func, title, icon, path) in _SPEC.items():
        pages[label] = st.Page(func, title=title, icon=icon, url_path=path, default=(label == default_label))
    st.session_state["_pages"] = pages
    return pages


def page(label: str):
    return st.session_state["_pages"][label]
