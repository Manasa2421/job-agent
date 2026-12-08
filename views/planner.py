"""⭐ Wishlist, 🔔 Reminders, 📅 Daily update and 🧠 Memory."""
from datetime import time

import streamlit as st

import storage
from tools.daily import daily_update
from tools.memory import forget
from tools.reminders import add_reminder, complete_reminder
from tools.wishlist import CATEGORIES, add_wishlist_item, complete_wishlist_item, delete_wishlist_item
from views.common import flash, show_flash


# ---------- Wishlist ----------
def wishlist_page():
    st.header("⭐ Wishlist")
    st.caption("Dream jobs, companies, skills to learn, personal goals. Add a date and Manu Agent reminds you.")
    show_flash()
    with st.form("new_wish", clear_on_submit=True):
        item = st.text_input("What do you want?", placeholder="Learn Apache Airflow")
        c1, c2 = st.columns(2)
        category = c1.selectbox("Category", CATEGORIES)
        remind = c2.date_input("Remind me on (optional)", value=None)
        notes = st.text_input("Notes (optional)")
        if st.form_submit_button("Add to wishlist") and item:
            flash(add_wishlist_item(item, category, remind.isoformat() if remind else "", notes))
            st.rerun()

    items = storage.load()["wishlist"]
    open_items = [w for w in items if not w["done"]]
    if not open_items:
        st.info("Your wishlist is empty. Add something above, or tell Manu Agent in Chat.")
    today = storage.today()
    for cat in CATEGORIES:
        group = sorted([w for w in open_items if w["category"] == cat], key=lambda w: w["remind_date"] or "9999")
        if not group:
            continue
        st.markdown(f"**{cat}**")
        for w in group:
            c1, c2, c3 = st.columns([6, 1, 1])
            when = ""
            if w["remind_date"]:
                flag = "⚠️ " if w["remind_date"] < today else ("👉 " if w["remind_date"] == today else "")
                when = f" ({flag}remind {w['remind_date']})"
            c1.write(f"{w['item']}{when}" + (f"  \n_{w['notes']}_" if w.get("notes") else ""))
            if c2.button("Done", key=f"wdone{w['id']}"):
                complete_wishlist_item(w["id"])
                st.rerun()
            if c3.button("Remove", key=f"wdel{w['id']}"):
                delete_wishlist_item(w["id"])
                st.rerun()
    done = [w for w in items if w["done"]]
    if done:
        with st.expander(f"Achieved ({len(done)})"):
            for w in done:
                st.write(f"✅ {w['item']}")


# ---------- Reminders ----------
def reminders_page():
    st.header("🔔 Reminders")
    with st.form("new_reminder", clear_on_submit=True):
        text = st.text_input("Reminder", placeholder="Follow up with the recruiter")
        c1, c2 = st.columns(2)
        due = c1.date_input("Date")
        at = c2.time_input("Time (optional)", value=time(9, 0))
        if st.form_submit_button("Add reminder") and text:
            add_reminder(text, due.isoformat(), at.strftime("%H:%M"))
            st.rerun()

    reminders = sorted([r for r in storage.load()["reminders"] if not r["done"]],
                       key=lambda r: (r["due_date"], r["due_time"]))
    if not reminders:
        st.info("Nothing pending.")
    today = storage.today()
    for r in reminders:
        c1, c2 = st.columns([6, 1])
        flag = "⚠️ " if r["due_date"] < today else ("👉 " if r["due_date"] == today else "")
        c1.write(f"{flag}**{r['due_date']} {r['due_time']}** {r['text']}")
        if c2.button("Done", key=f"done{r['id']}"):
            complete_reminder(r["id"])
            st.rerun()


# ---------- Daily update ----------
def daily_page():
    st.header("📅 Daily update")
    st.text(daily_update())


# ---------- Memory ----------
def memory_page():
    st.header("🧠 What Manu Agent remembers")
    st.caption("Manu Agent saves lasting facts you share (skills, goals, preferences) and uses them in every chat.")
    mems = storage.load()["memories"]
    if not mems:
        st.info("Nothing yet. Try telling it in Chat: \"I'm a Data Engineer with experience in Python and Spark.\"")
    for m in mems:
        c1, c2 = st.columns([6, 1])
        c1.write(m["fact"])
        if c2.button("Forget", key=f"forget{m['id']}"):
            forget(m["id"])
            st.rerun()
