"""💬 Chat: talk to Manu Agent like Claude - past chats, file attachments, live typing that keeps going
in the background, stop / retry / copy."""
import base64
import html
import re
from datetime import date, datetime, timedelta

import streamlit as st

import storage
import tasks
from tools.daily import due_now
from views import chatui

STARTERS = [
    ("🎯", "Check a job description against my resume"),
    ("🔎", "Find Data Engineer and AI Data Engineer jobs posted this week in Dallas"),
    ("📄", "Create a tailored resume and cover letter for my latest saved job"),
    ("📈", "Give me my weekly report and what to focus on next"),
]
FILE_TYPES = ["pdf", "png", "jpg", "jpeg", "gif", "webp", "docx", "txt", "md", "csv"]
IMAGE_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif",
               "webp": "image/webp"}
MAX_IMAGE_MB, MAX_PDF_MB, MAX_TEXT_CHARS = 5, 25, 40000


def open_chat(chat_id):
    """Opens a chat and remembers it (in the web address and on disk), like Claude's chat links."""
    st.session_state.chat_id = chat_id
    storage.ui_set(last_chat=chat_id)
    if chat_id:
        st.query_params["c"] = chat_id
    elif "c" in st.query_params:
        del st.query_params["c"]


def current_chat() -> dict:
    if st.session_state.pop("new_chat_requested", False):
        open_chat(None)
    else:
        address = st.query_params.get("c")
        if address and address != st.session_state.get("chat_id"):
            found = storage.load_chat(address)
            if found and found.get("mode", "chat") == "chat":
                st.session_state.chat_id = address
                storage.ui_set(last_chat=address)
        if "chat_id" not in st.session_state:  # a fresh tab or a refresh: continue where you left off
            st.session_state.chat_id = storage.ui_get("last_chat")
    chat_id = st.session_state.get("chat_id")
    chat = storage.load_chat(chat_id) if chat_id else None
    if chat is None or chat.get("mode", "chat") != "chat":
        chat = storage.new_chat()  # saved (and put in the address) when you send the first message
        st.session_state.chat_id = chat["id"]
        if "c" in st.query_params:
            del st.query_params["c"]
    elif st.query_params.get("c") != chat["id"]:
        st.query_params["c"] = chat["id"]
        storage.ui_set(last_chat=chat["id"])
    return chat


def _group(updated: str) -> str:
    day = updated[:10]
    today = date.today()
    if day == today.isoformat():
        return "Today"
    if day == (today - timedelta(days=1)).isoformat():
        return "Yesterday"
    if day >= (today - timedelta(days=7)).isoformat():
        return "Previous 7 days"
    if day >= (today - timedelta(days=30)).isoformat():
        return "Previous 30 days"
    return "Older"


def sidebar_chat_list():
    """Sidebar on the Chat page: new chat + recent chats grouped by date (like Claude)."""
    chats = storage.list_chats("chat")
    if not chats:
        return
    query = st.text_input("Search chats", placeholder="🔍 Search chats", label_visibility="collapsed",
                          key="chat_search")
    if query:
        chats = [c for c in chats if query.lower() in c["title"].lower()]
    active = st.session_state.get("chat_id")
    busy = {t.meta.get("chat_id") for t in tasks.running() if t.kind == "chat"}
    group = None
    for c in chats[:40]:
        g = _group(c["updated"])
        if g != group:
            st.caption(g)
            group = g
        label = ("⏳ " if c["id"] in busy else "") + c["title"]
        if st.button(label, key=f"chat_{c['id']}", width="stretch",
                     type="tertiary" if c["id"] != active else "secondary"):
            open_chat(c["id"])
            st.rerun()
    if active and any(c["id"] == active for c in chats):
        if st.button("🗑️ Delete this chat", width="stretch", key="delchat"):
            storage.delete_chat(active)
            open_chat(None)
            st.rerun()


def _safe_filename(name: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9 ._-]+", "", name).strip() or "file"
    return datetime.now().strftime("%Y%m%d-%H%M%S-") + stem


def _extract_text(name: str, raw: bytes) -> str:
    ext = name.rsplit(".", 1)[-1].lower()
    if ext == "docx":
        import io

        import docx
        d = docx.Document(io.BytesIO(raw))
        parts = [p.text for p in d.paragraphs]
        for table in d.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        return "\n".join(parts)
    return raw.decode("utf-8", errors="ignore")


def build_message(text: str, files: list):
    """Returns (content for Claude, text saved in the chat history)."""
    if not files:
        return text, text
    storage.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    blocks, notes, names = [], [], []
    for f in files:
        raw, name = f.getvalue(), f.name
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        path = storage.UPLOADS_DIR / _safe_filename(name)
        path.write_bytes(raw)
        names.append(name)
        mb = len(raw) / 1_000_000
        if ext in IMAGE_TYPES:
            if mb > MAX_IMAGE_MB:
                notes.append(f"(The image {name} is too large to look at: {mb:.1f} MB, limit {MAX_IMAGE_MB} MB.)")
                continue
            blocks.append({"type": "image", "source": {"type": "base64", "media_type": IMAGE_TYPES[ext],
                                                        "data": base64.b64encode(raw).decode()}})
            notes.append(f"Attached image: {name}")
        elif ext == "pdf":
            if mb > MAX_PDF_MB:
                notes.append(f"(The PDF {name} is too large: {mb:.1f} MB, limit {MAX_PDF_MB} MB.)")
                continue
            blocks.append({"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                                           "data": base64.b64encode(raw).decode()}})
            notes.append(f"Attached PDF: {name} (saved at: {path})")
        else:
            content = _extract_text(name, raw)[:MAX_TEXT_CHARS]
            blocks.append({"type": "text", "text": f"Content of the attached file {name}:\n\n{content}"})
            notes.append(f"Attached file: {name} (saved at: {path})")
    message = (text or "Please look at the attached file(s).") + "\n\n" + "\n".join(notes)
    blocks.append({"type": "text", "text": message})
    history_text = (text or "") + "\n\n📎 " + ", ".join(names)
    return blocks, history_text.strip()


def first_name() -> str:
    for m in storage.load()["memories"]:
        found = re.search(r"\b(?i:name is) ([A-Z][a-z]+)", m["fact"]) or re.search(r"^([A-Z][a-z]+) [A-Z][a-z]+\b", m["fact"])
        if found:
            return found.group(1)
    return ""


def greeting() -> str:
    h = datetime.now().hour
    part = "Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening"
    name = first_name()
    return f"{part}, {name}" if name else part


def show_background_news():
    """Results of the background helper (email check, daily job search) since you last looked."""
    data = storage.load()
    seen = st.session_state.setdefault("seen_news", set())
    news = []
    if data.get("last_email_summary") and data.get("last_email_summary_at") not in seen:
        news.append(("📥 Email check", data["last_email_summary_at"], data["last_email_summary"]))
    alert = data["scheduler"].get("last_job_alert_summary")
    if alert and ("job" + data["scheduler"].get("last_job_alert", "")) not in seen:
        news.append(("🆕 Daily job search", data["scheduler"].get("last_job_alert", ""), alert))
    for title, stamp, text in news:
        with st.expander(f"{title} ({stamp})"):
            st.markdown(text)
    if news:
        seen.update({data.get("last_email_summary_at"), "job" + data["scheduler"].get("last_job_alert", "")})


def chat_page(web: bool):
    chat = current_chat()
    empty = not chat["messages"]
    if empty:
        st.markdown(f"<div class='manu-hello'>🤖 {greeting()}</div>", unsafe_allow_html=True)
        st.markdown("<div class='manu-sub'>How can I help you today?</div>", unsafe_allow_html=True)
        due = due_now()
        if due:
            st.warning("**Due today:** " + " | ".join(due))
        show_background_news()
        cols = st.columns(2)
        for i, (icon, text) in enumerate(STARTERS):
            if cols[i % 2].button(f"{icon}  {text}", width="stretch", key=f"starter{i}"):
                st.session_state.pending = text
                st.rerun()
    else:
        st.markdown(f"<div class='manu-title'>{html.escape(chat['title'])}</div>", unsafe_allow_html=True)
        chatui.render_messages(chat, web=web)

    busy = chatui.render_status(chat, web=web)
    submitted = st.chat_input("Reply to Manu..." if not empty else "How can I help you today?",
                              accept_file="multiple", file_type=FILE_TYPES, disabled=busy, key="chat_box")
    pending = st.session_state.pop("pending", None)
    if submitted is not None:
        text, files = (submitted.text or "").strip(), list(submitted.files or [])
    elif pending and not busy:
        text, files = pending, []
    else:
        return
    if not text and not files:
        return
    content, history_text = build_message(text, files)
    chatui.send(chat, content, history_text, web=web)
    open_chat(chat["id"])
    st.rerun()
