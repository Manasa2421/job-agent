"""Shared helpers for all pages."""
from datetime import date

import anthropic
import streamlit as st

import core
import storage

WEB_ERROR = ("Web search didn't work. It may need to be turned on for your account: in Claude Console "
             "(platform.claude.com), open Settings, then Privacy, and allow web search. Details: ")


def client():
    """The Claude connection, or None (with a message) if the key is missing."""
    if st.session_state.get("client") is None:
        try:
            st.session_state.client = core.get_client()
        except core.MissingKeyError:
            st.session_state.client = None
    return st.session_state.client


def reset_client():
    st.session_state.client = None


def flash(msg: str):
    """Show a message after the page reloads."""
    st.session_state.flash = msg


def show_flash():
    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"))


def goto(label: str, pending: str = None, new_chat: bool = False):
    """Open another page (optionally a new chat, or with a message to send in Chat)."""
    import nav
    if pending:
        st.session_state.pending = pending
    if new_chat or pending:
        st.session_state.new_chat_requested = True
    st.switch_page(nav.page(label))


def show_api_error(e: Exception, web: bool = False):
    if isinstance(e, core.MissingKeyError) or isinstance(e, anthropic.AuthenticationError):
        st.error("🔑 Your Claude API key isn't working (it may have expired). "
                 "Open **⚙️ Settings** and paste a new key. It takes one minute.")
        if st.button("Open Settings", key=f"keyfix{id(e)}"):
            reset_client()
            goto("⚙️ Settings")
    elif isinstance(e, anthropic.RateLimitError):
        st.error("Claude is busy (rate limit). Wait a minute and try again.")
    elif isinstance(e, anthropic.BadRequestError) and "credit balance" in str(e).lower():
        st.error("💳 Your Claude credit balance is too low. Add credit at platform.claude.com (Billing), then try again.")
    elif web and isinstance(e, (anthropic.BadRequestError, anthropic.PermissionDeniedError)):
        st.error(WEB_ERROR + str(e))
    elif isinstance(e, anthropic.APIConnectionError):
        st.error("Couldn't reach Claude. Check your internet connection and try again.")
    else:
        st.error(f"Something went wrong: {e}")


def start_task(key: str, title: str, prompt, *, web: bool = False, extra_system: str = "",
               max_searches: int = 5, on_done=None, meta: dict = None):
    """Starts AI work in the background. It keeps running when you switch pages."""
    import tasks
    return tasks.start(key, title, prompt, web=web, extra_system=extra_system, max_searches=max_searches,
                       on_done=on_done, meta=meta)


@st.fragment(run_every=1)
def _live_task(key: str):
    import tasks
    t = tasks.get(key)
    if t is None or not t.running:
        st.rerun(scope="app")  # finished: reload the page so it shows the result
        return
    with st.container(border=True):
        secs = int(__import__("time").time() - t.started)
        st.markdown(f"⏳ **{t.title}** · {secs}s")
        if t.steps:
            st.caption("🛠️ " + " → ".join(t.steps[-6:]))
        if t.tool:
            st.caption(f"🔧 {t.tool}...")
        if t.text:
            preview = t.text[-800:]
            st.markdown(("..." if len(t.text) > 800 else "") + preview + " ▌")
        if t.stopping:
            st.caption("Stopping...")
        elif st.button("⏹ Stop", key=f"stop_{key}"):
            t.stop()
    st.caption("You can switch pages. Manu keeps working, and the result will be here when you come back.")


def task_box(key: str, *, show_result: bool = True, done_text: str = ""):
    """Shows a background task: live progress while running, then its result or error.
    Returns the task (or None)."""
    import tasks
    t = tasks.get(key)
    if t is None:
        return None
    if t.running:
        _live_task(key)
        return t
    if t.status == "error":
        st.error(t.error)
        c1, c2 = st.columns([1, 5])
        if c1.button("Dismiss", key=f"dis_{key}"):
            tasks.clear(key)
            st.rerun()
        if t.error_is_key and c2.button("Open Settings", key=f"keyfix_{key}"):
            tasks.clear(key)
            goto("⚙️ Settings")
        return t
    with st.container(border=True):
        c1, c2 = st.columns([6, 1])
        c1.markdown(f"✅ **{t.title}**" + (" (stopped)" if t.status == "stopped" else "")
                    + (f" · {done_text}" if done_text else ""))
        if c2.button("Hide", key=f"hide_{key}", width="stretch"):
            tasks.clear(key)
            st.rerun()
        if show_result and t.result:
            st.markdown(t.result)
    return t


def is_running(key: str) -> bool:
    import tasks
    t = tasks.get(key)
    return bool(t and t.running)


def download_buttons(doc: dict, key: str):
    """Word + PDF download buttons for a created document."""
    cols = st.columns(max(len(doc["files"]), 1))
    for col, rel in zip(cols, doc["files"]):
        path = storage.DATA_DIR / rel
        if not path.exists():
            col.caption(f"(file missing: {path.name})")
            continue
        is_pdf = path.suffix.lower() == ".pdf"
        col.download_button(
            ("📕 Download PDF" if is_pdf else "📘 Download Word"), data=path.read_bytes(), file_name=path.name,
            mime="application/pdf" if is_pdf else
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            key=f"dl{key}{doc['id']}{path.suffix}", width="stretch")


def key_days_left():
    try:
        return (date.fromisoformat(storage.settings().get("key_expires", "")) - date.today()).days
    except ValueError:
        return None


def role_sections(rows: list, render):
    """Shows rows in two tabs: Data/AI Data Engineer roles, and all roles."""
    from tools.roles import ALL_SECTION, DATA_SECTION, is_data_role
    data_rows = [r for r in rows if is_data_role(r.get("role") or r.get("title", ""))]
    t1, t2 = st.tabs([f"{DATA_SECTION} ({len(data_rows)})", f"{ALL_SECTION} ({len(rows)})"])
    with t1:
        render(data_rows, "d") if data_rows else st.info("No Data Engineer or AI Data Engineer roles in this list yet.")
    with t2:
        render(rows, "a") if rows else st.info("Nothing here yet.")
