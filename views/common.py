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


def goto(page: str, pending: str = None):
    """Open another page (optionally with a message to send in Chat)."""
    st.session_state.goto = page
    if pending:
        st.session_state.pending = pending
    st.rerun()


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


def run_ai(prompt, history=None, web: bool = False, spinner: str = "Working on it...", extra_system: str = "",
           max_searches: int = 5):
    """Runs one AI request with a spinner. Returns the reply text, or None if it failed (error is shown)."""
    c = client()
    if c is None:
        show_api_error(core.MissingKeyError())
        return None
    try:
        with st.spinner(spinner):
            return core.run_turn(c, history or [], prompt, web=web, extra_system=extra_system,
                                 max_searches=max_searches)
    except (anthropic.APIError, core.MissingKeyError) as e:
        show_api_error(e, web)
        return None


def stream_reply(history, content, web: bool = False, extra_system: str = ""):
    """Shows the reply word by word as it's written (like Claude). Returns the text, or None on error."""
    c = client()
    if c is None:
        show_api_error(core.MissingKeyError())
        return None
    status, box = st.empty(), st.empty()
    text = ""
    status.caption("💭 Thinking...")
    try:
        for kind, value in core.stream_turn(c, history, content, web=web, extra_system=extra_system):
            if kind == "tool":
                status.caption(f"🔧 {core.tool_label(value)}...")
            else:
                text += value
                status.empty()
                box.markdown(text + " ▌")
    except (anthropic.APIError, core.MissingKeyError) as e:
        status.empty()
        box.markdown(text)
        show_api_error(e, web)
        return None
    status.empty()
    box.markdown(text or "_(no reply)_")
    return text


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
