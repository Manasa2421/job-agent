"""📁 Documents: every resume, cover letter and prep sheet Manu Agent created."""
import streamlit as st

import storage
from tools.documents import delete_document
from views.common import download_buttons, flash, show_flash


def documents_page():
    st.header("📁 Documents")
    st.caption("Tailored resumes, cover letters and prep sheets, as Word and PDF. Ask Manu Agent in Chat or use "
               "Applications > Apply helper to create new ones.")
    show_flash()
    docs = sorted(storage.load()["documents"], key=lambda d: d["created"], reverse=True)
    if not docs:
        st.info("No documents yet. Try: Applications > Apply helper > 📄 Tailored resume.")
        return
    kinds = ["All"] + sorted({d["kind"] for d in docs})
    kind = st.selectbox("Show", kinds)
    for d in docs:
        if kind != "All" and d["kind"] != kind:
            continue
        with st.container(border=True):
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{d['title']}**")
            c1.caption(f"{d['kind']} · created {d['created']}")
            if c2.button("🗑️ Delete", key=f"deldoc{d['id']}"):
                delete_document(d["id"])
                flash("Document deleted.")
                st.rerun()
            download_buttons(d, "docs")
