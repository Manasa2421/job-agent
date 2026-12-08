"""💬 Chat: talk to Manu Agent like Claude, with past chats, file attachments and live typing."""
import base64
import re
from datetime import datetime

import streamlit as st

import storage
from tools.daily import due_now
from tools.documents import documents_since
from views.common import download_buttons, stream_reply

STARTERS = [
    "Help me check a job description against my resume",
    "Find Data Engineer and AI Data Engineer jobs posted this week in Dallas",
    "Create a tailored resume and cover letter for my latest saved job",
    "Give me my weekly report and what to focus on next",
]
FILE_TYPES = ["pdf", "png", "jpg", "jpeg", "gif", "webp", "docx", "txt", "md", "csv"]
IMAGE_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif",
               "webp": "image/webp"}
MAX_IMAGE_MB, MAX_PDF_MB, MAX_TEXT_CHARS = 5, 25, 40000


def current_chat() -> dict:
    chat = None
    if st.session_state.get("chat_id"):
        chat = storage.load_chat(st.session_state.chat_id)
    if chat is None or chat.get("mode", "chat") != "chat":
        chat = storage.new_chat()
        st.session_state.chat_id = chat["id"]
    return chat


def sidebar_chat_list():
    """Shown in the sidebar on the Chat page: new chat + recent chats."""
    if st.button("➕ New chat", width="stretch", key="newchat"):
        st.session_state.chat_id = None
        st.rerun()
    chats = storage.list_chats("chat")
    if not chats:
        return
    st.caption("Recent chats")
    active = st.session_state.get("chat_id")
    for c in chats[:20]:
        if st.button(("▸ " if c["id"] == active else "") + c["title"], key=f"chat_{c['id']}", width="stretch",
                     type="secondary"):
            st.session_state.chat_id = c["id"]
            st.rerun()
    if active and any(c["id"] == active for c in chats):
        if st.button("🗑️ Delete this chat", width="stretch", key="delchat"):
            storage.delete_chat(active)
            st.session_state.chat_id = None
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
    if not chat["messages"]:
        show_background_news()
    due = due_now()
    if due:
        st.warning("**Due today:** " + " | ".join(due))

    docs_by_id = {d["id"]: d for d in storage.load()["documents"]}
    for i, msg in enumerate(chat["messages"]):
        with st.chat_message(msg["role"], avatar="🤖" if msg["role"] == "assistant" else None):
            st.markdown(msg["content"])
            for doc_id in msg.get("docs", []):
                if doc_id in docs_by_id:
                    st.caption(f"📄 {docs_by_id[doc_id]['title']}")
                    download_buttons(docs_by_id[doc_id], f"m{i}")

    if not chat["messages"]:
        st.markdown("### Hi, I'm Manu Agent. How can I help today?")
        st.caption("Ask anything, paste a job description, or attach a file (PDF, Word, image) with the 📎 button.")
        cols = st.columns(2)
        for i, text in enumerate(STARTERS):
            if cols[i % 2].button(text, width="stretch", key=f"starter{i}"):
                st.session_state.pending = text
                st.rerun()

    submitted = st.chat_input("Message Manu Agent...", accept_file="multiple", file_type=FILE_TYPES)
    pending = st.session_state.pop("pending", None)
    if submitted is not None:
        text, files = (submitted.text or "").strip(), list(submitted.files or [])
    elif pending:
        text, files = pending, []
    else:
        return
    if not text and not files:
        return

    content, history_text = build_message(text, files)
    with st.chat_message("user"):
        st.markdown(history_text)
    started = storage.now()
    with st.chat_message("assistant", avatar="🤖"):
        reply = stream_reply(chat["messages"], content, web=web)
        if reply is None:
            return
        new_docs = documents_since(started)
        for doc in new_docs:
            st.caption(f"📄 {doc['title']}")
            download_buttons(doc, "new")
    chat["messages"].append({"role": "user", "content": history_text})
    chat["messages"].append({"role": "assistant", "content": reply, "docs": [d["id"] for d in new_docs]})
    storage.save_chat(chat)
    st.rerun()
