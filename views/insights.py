"""📊 Insights: weekly report, skill gaps, and Excel export."""
import pandas as pd
import streamlit as st

import storage
from tools.insights import excel_bytes, response_rate, skill_gaps, week_stats, weekly_report
from tools.wishlist import add_wishlist_item
from views.common import flash, goto, run_ai, show_flash


def insights_page():
    st.header("📊 Insights")
    show_flash()
    t_week, t_gaps, t_export = st.tabs(["📈 Weekly report", "🧩 Skill gaps", "⬇️ Export to Excel"])
    with t_week:
        weekly_view()
    with t_gaps:
        gaps_view()
    with t_export:
        export_view()


def _delta(now: int, before: int):
    return None if now == before else now - before


def weekly_view():
    w, prev = week_stats(0), week_stats(1)
    st.caption(f"{w['start']} to {w['end']} (compared with the week before)")
    c = st.columns(4)
    c[0].metric("Applications sent", w["applied"], _delta(w["applied"], prev["applied"]))
    c[1].metric("Interviews", w["interviews"], _delta(w["interviews"], prev["interviews"]))
    c[2].metric("Offers", w["offers"], _delta(w["offers"], prev["offers"]))
    c[3].metric("Rejections", w["rejections"], _delta(w["rejections"], prev["rejections"]),
                delta_color="inverse")
    c = st.columns(4)
    c[0].metric("Recruiter notes sent", w["notes_sent"], _delta(w["notes_sent"], prev["notes_sent"]))
    c[1].metric("Accepted", w["accepted"])
    c[2].metric("Replies", w["replies"], _delta(w["replies"], prev["replies"]))
    rate, n = response_rate(30)
    c[3].metric("Response rate (30 days)", f"{rate}%" if rate is not None else "-",
                help=f"Applications from the last 30 days ({n}) that got an interview, offer or rejection.")

    st.markdown("**Applications per day**")
    st.bar_chart(pd.DataFrame({"Applications": list(w["per_day"].values())}, index=list(w["per_day"].keys())))
    if w["by_interest"]:
        st.markdown("**By interest area**")
        st.bar_chart(pd.DataFrame({"Applications": list(w["by_interest"].values())},
                                  index=list(w["by_interest"].keys())), horizontal=True)

    if st.button("✨ What should I focus on next week?", type="primary"):
        advice = run_ai("Here is my weekly job-search report:\n\n" + weekly_report() + "\n\nGive me 3-5 specific, "
                        "practical things to focus on next week, based on these numbers and what you know about "
                        "me. Be encouraging and concrete.", spinner="Thinking about your week...")
        if advice:
            st.session_state.week_advice = advice
    if st.session_state.get("week_advice"):
        st.info(st.session_state.week_advice)


def gaps_view():
    gaps = skill_gaps()
    checks = len(storage.load()["ats_history"])
    if not gaps:
        st.info("No skill gaps yet. Every time Manu Agent runs an ATS check (in Chat or the Apply helper), it "
                "remembers which skills were missing. After a few checks, the most common gaps show up here.")
        return
    st.caption(f"Based on {checks} ATS check(s). These skills were missing most often from your resume:")
    df = pd.DataFrame([{"Skill": s, "Missing in (checks)": n, "Of those, required": r} for s, n, r in gaps[:20]])
    st.dataframe(df, width="stretch", hide_index=True)

    wish = {w["item"].lower() for w in storage.load()["wishlist"]}
    st.markdown("**Add the top skills to your Wishlist (Skill to learn)**")
    for s, n, _ in gaps[:5]:
        c1, c2 = st.columns([4, 1])
        c1.write(f"{s} (missing {n}x)")
        label = f"Learn {s}"
        if label.lower() in wish:
            c2.caption("✅ On wishlist")
        elif c2.button("Add", key=f"gap_{s}"):
            add_wishlist_item(label, "Skill to learn", notes=f"Missing in {n} ATS check(s)")
            flash(f"Added '{label}' to your Wishlist.")
            st.rerun()
    if st.button("📚 Make me a learning plan for my top gaps"):
        top = ", ".join(s for s, _, _ in gaps[:5])
        goto("💬 Chat", pending=f"Make me a practical 4-week learning plan for these skills that keep showing up "
                                f"as missing in my ATS checks: {top}. Include free resources and a small project "
                                "I can put on GitHub and my resume. Then save it as a document.")


def export_view():
    st.write("Download everything in one Excel file: Applications, Recruiters, Job leads, Reminders and Wishlist "
             "(one sheet each).")
    st.download_button("⬇️ Download Excel file", data=excel_bytes(),
                       file_name=f"Manu Agent export {storage.today()}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
