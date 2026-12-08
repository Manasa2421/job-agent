"""🎤 Interview prep: mock interviews with feedback, and company prep sheets."""
import streamlit as st

import storage
from tools.documents import create_text_document
from views.common import download_buttons, flash, run_ai, show_flash, stream_reply

INTERVIEW_TYPES = {
    "Mixed (technical + behavioral)": "a mix of technical and behavioral questions",
    "Technical: SQL, Python, Spark, data pipelines": "technical data engineering questions (SQL, Python, Spark, "
                                                     "ETL/ELT pipelines, data modeling, cloud)",
    "System design for data": "data system design questions (pipelines, warehouses, streaming, scaling)",
    "Behavioral (STAR stories)": "behavioral questions answered with the STAR method",
    "Recruiter screen": "a recruiter phone screen (background, motivation, salary, availability, visa status)",
}


def interview_rules(meta: dict) -> str:
    return (
        "MOCK INTERVIEW MODE. You are a friendly but realistic interviewer for the role "
        f"'{meta.get('role', 'Data Engineer')}' at '{meta.get('company') or 'a company'}'. Ask "
        f"{meta.get('style', 'a mix of questions')}, {meta.get('questions', 5)} questions in total, ONE at a time, "
        "numbered (Question 1 of N). Call get_resume once at the start so questions fit the candidate. "
        + (f"Base questions on this job description:\n{meta['jd'][:6000]}\n" if meta.get("jd") else "")
        + "After each answer give: a score out of 10, what was good, what to improve, and a short stronger sample "
        "answer that uses only real facts from the resume (never invent experience). Then ask the next question. "
        "After the last question, or when the candidate asks to finish, give a final summary: score per question, "
        "average score, top 3 strengths, top 3 things to practise. Keep each message short.")


def interview_page():
    st.header("🎤 Interview prep")
    show_flash()
    t_mock, t_prep = st.tabs(["🗣️ Mock interview", "🏢 Company prep sheet"])
    with t_mock:
        mock_view()
    with t_prep:
        prep_view()


def _start_form():
    data = storage.load()
    apps = data["applications"]
    labels = {"(type a role instead)": None} | {f"#{a['id']} {a['role']} @ {a['company']}": a for a in apps}
    pick = st.selectbox("Practise for", list(labels), key="iv_pick")
    app = labels[pick]
    c1, c2 = st.columns(2)
    role = c1.text_input("Role", value=app["role"] if app else "Data Engineer", key=f"iv_role{pick}")
    company = c2.text_input("Company (optional)", value=app["company"] if app else "", key=f"iv_co{pick}")
    c3, c4 = st.columns([3, 1])
    style = c3.selectbox("Interview type", list(INTERVIEW_TYPES), key="iv_style")
    questions = c4.number_input("Questions", 3, 10, 5, key="iv_n")
    jd = st.text_area("Job description (optional, makes questions more realistic)",
                      value=(app or {}).get("job_description", ""), height=120, key=f"iv_jd{pick}")
    if st.button("▶️ Start mock interview", type="primary"):
        meta = {"role": role, "company": company, "style": INTERVIEW_TYPES[style], "questions": int(questions),
                "jd": jd}
        chat = storage.new_chat(title=f"{role}" + (f" @ {company}" if company else ""), mode="interview", meta=meta)
        st.session_state.iv_chat = chat["id"]
        st.session_state.iv_start = True
        storage.save_chat(dict(chat, messages=[{"role": "user", "content": "Start the mock interview."}]))
        st.rerun()


def mock_view():
    chat = storage.load_chat(st.session_state["iv_chat"]) if st.session_state.get("iv_chat") else None
    if chat is None:
        st.markdown("Practise with a realistic interview. Manu Agent asks one question at a time, scores your answer "
                    "and shows how to make it stronger.")
        _start_form()
        past = storage.list_chats("interview")
        if past:
            st.caption("Past mock interviews")
            for c in past[:10]:
                if st.button(f"{c['title']} · {c['updated']}", key=f"iv_{c['id']}"):
                    st.session_state.iv_chat = c["id"]
                    st.rerun()
        return

    c1, c2 = st.columns([3, 1])
    c1.subheader(chat["title"])
    if c2.button("⬅️ Back", width="stretch"):
        st.session_state.pop("iv_chat", None)
        st.rerun()
    rules = interview_rules(chat.get("meta", {}))
    msgs = chat["messages"]
    for m in msgs[1:]:  # the first message is the hidden "Start the mock interview."
        with st.chat_message(m["role"], avatar="🤖" if m["role"] == "assistant" else None):
            st.markdown(m["content"])

    if st.session_state.pop("iv_start", False) and len(msgs) == 1:
        with st.chat_message("assistant", avatar="🤖"):
            reply = stream_reply([], msgs[0]["content"], extra_system=rules)
        if reply:
            msgs.append({"role": "assistant", "content": reply})
            storage.save_chat(chat)
            st.rerun()
        return

    answer = st.chat_input("Type your answer...", key="iv_input")
    if st.button("🏁 Finish and get my summary"):
        answer = "Please finish the interview now and give me my final summary."
    if not answer:
        return
    with st.chat_message("user"):
        st.markdown(answer)
    with st.chat_message("assistant", avatar="🤖"):
        reply = stream_reply(msgs, answer, extra_system=rules)
    if reply:
        msgs += [{"role": "user", "content": answer}, {"role": "assistant", "content": reply}]
        storage.save_chat(chat)
        st.rerun()


def prep_view():
    st.markdown("One click gives you a prep sheet: what the company does, recent news, tech stack, culture, likely "
                "interview questions and smart questions to ask. Saved as Word and PDF.")
    data = storage.load()
    labels = {"(type a company)": None} | {f"#{a['id']} {a['role']} @ {a['company']}": a
                                           for a in data["applications"]}
    pick = st.selectbox("For", list(labels), key="pp_pick")
    app = labels[pick]
    c1, c2 = st.columns(2)
    company = c1.text_input("Company", value=app["company"] if app else "", key=f"pp_co{pick}")
    role = c2.text_input("Role", value=app["role"] if app else "Data Engineer", key=f"pp_role{pick}")
    if st.button("🏢 Create prep sheet", type="primary") and company:
        md = run_ai(
            f"Research {company} for my interview for the {role} role. Search the web, then write a prep sheet in "
            "markdown with these sections: Company in 60 seconds; Products and customers; Recent news (last 6 "
            "months, with dates); Tech and data stack (what's publicly known, say if unsure); Culture and values; "
            "Likely interview questions for this role (8, with a one-line tip each, tied to my resume); Questions I "
            "should ask them (5); My talking points (3 real things from my resume that fit). Be accurate; don't "
            "invent facts. Reply with only the markdown.",
            web=True, spinner="Researching the company (1-2 minutes)...", max_searches=8)
        if md:
            create_text_document(f"Prep sheet - {company} ({role})", md, kind="Prep sheet", company=company, role=role)
            st.session_state.pp_last = md
            flash("Your prep sheet is ready (also saved in 📁 Documents).")
            st.rerun()
    docs = [d for d in storage.load()["documents"] if d["kind"] == "Prep sheet"]
    if st.session_state.get("pp_last") and docs:
        latest = max(docs, key=lambda d: d["created"])
        download_buttons(latest, "pp")
        with st.expander("Read it here", expanded=True):
            st.markdown(st.session_state.pp_last)
