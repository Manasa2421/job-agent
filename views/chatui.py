"""Shared chat screen (used by 💬 Chat and 🎤 Mock interview).
Replies are written by a background task, so they keep going when you leave the page."""
import streamlit as st

import storage
import tasks
from tools.documents import documents_since
from views.common import download_buttons

AVATAR = "🤖"


def task_key(chat_id: str) -> str:
    return f"chat:{chat_id}"


def _save_reply(t):
    """Runs in the background when a reply is finished: adds it to the chat file."""
    chat = storage.load_chat(t.meta["chat_id"])
    if chat is None or not t.result:
        return
    docs = [d["id"] for d in documents_since(t.started_stamp)]
    chat["messages"].append({"role": "assistant", "content": t.result, "docs": docs, "steps": t.steps})
    storage.save_chat(chat)


def send(chat: dict, content, history_text: str, *, web: bool = False, extra_system: str = "", title: str = ""):
    """Saves the user's message and starts the reply in the background."""
    history = list(chat["messages"])
    chat["messages"].append({"role": "user", "content": history_text})
    storage.save_chat(chat)
    tasks.start(task_key(chat["id"]), title or ("Reply: " + (history_text[:40] or "chat")), content,
                history=history, web=web, extra_system=extra_system, on_done=_save_reply, kind="chat",
                meta={"chat_id": chat["id"], "content": content, "web": web, "extra_system": extra_system})


def retry(chat: dict, *, web: bool, extra_system: str = ""):
    """Asks again for the last answer (like Claude's retry button)."""
    msgs = chat["messages"]
    if msgs and msgs[-1]["role"] == "assistant":
        msgs.pop()
    if not msgs or msgs[-1]["role"] != "user":
        return
    last = msgs.pop()
    t = tasks.get(task_key(chat["id"]))
    content = t.meta.get("content") if (t and t.meta.get("content")) else last["content"]
    storage.save_chat(chat)
    tasks.clear(task_key(chat["id"]))
    send(chat, content, last["content"], web=web, extra_system=extra_system)


def render_messages(chat: dict, *, skip_first: bool = False, web: bool = False, extra_system: str = ""):
    docs_by_id = {d["id"]: d for d in storage.load()["documents"]}
    msgs = chat["messages"][1:] if skip_first else chat["messages"]
    t = tasks.get(task_key(chat["id"]))
    busy = bool(t and t.running)
    last_assistant = max((i for i, m in enumerate(msgs) if m["role"] == "assistant"), default=-1)
    for i, msg in enumerate(msgs):
        if msg["role"] == "user":
            with st.chat_message("user"):
                st.markdown(msg["content"])
            continue
        with st.chat_message("assistant", avatar=AVATAR):
            if msg.get("steps"):
                with st.expander(f"Used {len(msg['steps'])} tool(s)"):
                    for s in msg["steps"]:
                        st.caption(f"• {s}")
            st.markdown(msg["content"])
            for doc_id in msg.get("docs", []):
                if doc_id in docs_by_id:
                    st.caption(f"📄 {docs_by_id[doc_id]['title']}")
                    download_buttons(docs_by_id[doc_id], f"m{chat['id']}{i}")
            c1, c2, _ = st.columns([1, 1, 8])
            with c1.popover("📋", help="Copy", type="tertiary"):
                st.caption("Click the copy icon at the top-right of the box.")
                st.code(msg["content"], language=None, wrap_lines=True)
            if i == last_assistant and not busy:
                if c2.button("🔄", key=f"retry{chat['id']}{i}", help="Try again", type="tertiary"):
                    retry(chat, web=web, extra_system=extra_system)
                    st.rerun()


@st.fragment(run_every=0.6)
def live_reply(chat_id: str):
    """Shows the reply word by word while it's being written (refreshes itself)."""
    t = tasks.get(task_key(chat_id))
    if t is None or not t.running:
        st.rerun(scope="app")  # finished: show the saved reply
        return
    with st.chat_message("assistant", avatar=AVATAR):
        if t.steps:
            st.caption("🛠️ " + " → ".join(t.steps))
        if t.text:
            st.markdown(t.text + " ▌")
        else:
            st.caption(f"💭 {t.tool or 'Thinking'}...")
        if t.tool and t.text:
            st.caption(f"🔧 {t.tool}...")
        if t.stopping:
            st.caption("Stopping...")
        elif st.button("⏹ Stop", key=f"stop{chat_id}"):
            t.stop()
    st.caption("You can switch pages. Manu keeps working and the answer will be here when you come back.")


def render_status(chat: dict, *, web: bool = False, extra_system: str = "") -> bool:
    """Live reply while running, or an error with Retry. Returns True while a reply is being written."""
    t = tasks.get(task_key(chat["id"]))
    if t is None:
        return False
    if t.running:
        live_reply(chat["id"])
        return True
    if t.status == "error":
        st.error(t.error)
        c1, c2, c3 = st.columns([1, 1, 4])
        if c1.button("🔄 Retry", key=f"err_retry{chat['id']}"):
            retry(chat, web=t.meta.get("web", web), extra_system=t.meta.get("extra_system", extra_system))
            st.rerun()
        if c2.button("Dismiss", key=f"err_dis{chat['id']}"):
            tasks.clear(task_key(chat["id"]))
            st.rerun()
        if t.error_is_key and c3.button("Open Settings", key=f"err_key{chat['id']}"):
            tasks.clear(task_key(chat["id"]))
            from views.common import goto
            goto("⚙️ Settings")
    return False
