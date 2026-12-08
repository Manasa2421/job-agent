"""Manu Agent's background helper. It runs quietly all the time (started by the installer) and:
- checks your Gmail for application emails every 6 hours,
- searches for new jobs once a day (Data Engineer & AI Data Engineer first),
- shows a morning pop-up on your Mac with today's reminders and follow-ups,
- warns you before your Claude API key expires.
Run `python scheduler.py --once` to do one round now (for testing)."""
import subprocess
import sys
import time
import traceback
from datetime import date, datetime, timedelta

import anthropic
from dotenv import load_dotenv

import core
import storage
from tools.email_sync import email_configured, sync_job_emails
from tools.reminders import add_reminder

CHECK_EVERY_SECONDS = 300
EMAIL_EVERY_HOURS = 6


def log(msg: str) -> None:
    print(f"[{storage.now()}] {msg}", flush=True)


def notify(title: str, text: str) -> None:
    """Mac notification (top-right pop-up)."""
    def q(s):
        return s.replace("\\", "\\\\").replace('"', '\\"')
    try:
        subprocess.run(["osascript", "-e", f'display notification "{q(text)}" with title "{q(title)}"'],
                       check=False, timeout=15)
    except (OSError, subprocess.SubprocessError) as e:
        log(f"Notification failed: {e}")


@storage.atomic
def mark(**values) -> None:
    data = storage.load()
    data["scheduler"].update(values)
    storage.save(data)


def _after(hhmm: str, now: datetime) -> bool:
    try:
        h, m = (int(x) for x in hhmm.split(":"))
    except ValueError:
        h, m = 8, 0
    return (now.hour, now.minute) >= (h, m)


def _hours_since(stamp: str) -> float:
    if not stamp:
        return 9999
    try:
        return (datetime.now() - datetime.strptime(stamp, "%Y-%m-%d %H:%M")).total_seconds() / 3600
    except ValueError:
        return 9999


def run_email_sync(client) -> str:
    """Reads new job emails first; only asks the AI (which costs credit) when there is something new."""
    result = sync_job_emails(7)
    if "--- EMAIL" not in result:
        summary = result  # nothing new, or Gmail couldn't be reached
    else:
        summary = core.run_turn(client, [], "Here is the output of sync_job_emails (new job emails from the last "
                                             "7 days). Follow its instructions now (don't call sync_job_emails "
                                             "again), then reply with a short summary.\n\n" + result)
    with storage.locked():
        data = storage.load()
        data["last_email_summary"] = summary
        data["last_email_summary_at"] = storage.now()
        storage.save(data)
    return summary


def job_alert_prompt(settings: dict, interests: list) -> str:
    roles = ", ".join(interests) if interests else "the roles I'm targeting"
    visa = (" I need visa sponsorship: note what each posting says about sponsorship." if settings.get(
        "needs_sponsorship") else "")
    return (f"Daily job alert. Search the web for job postings from the last 24-48 hours in "
            f"{settings.get('job_location') or 'the United States'} (remote is fine too). Look first for "
            f"Data Engineer and AI Data Engineer roles, then other roles matching: {roles}.{visa} Find up to 12 "
            "real, currently open postings with direct links. Call save_job_leads with them (with keywords and "
            "sponsorship as the posting states). Reply with a 2-sentence summary.")


def run_job_alerts(client, settings: dict) -> str:
    data = storage.load()
    summary = core.run_turn(client, [], job_alert_prompt(settings, data["interests"]), web=True, max_searches=8)
    mark(last_job_alert_summary=summary)
    return summary


def morning_text(data: dict) -> str:
    t = storage.today()
    reminders = sum(1 for r in data["reminders"] if not r["done"] and r["due_date"] <= t)
    cutoff = (date.today() - timedelta(days=7)).isoformat()
    follow = sum(1 for a in data["applications"] if a["status"] == "Applied" and a["last_updated"] <= cutoff)
    new_jobs = sum(1 for j in data["job_leads"] if j.get("found_on") == t)
    interviews = sum(1 for a in data["applications"] if a["status"] == "Interviewing")
    parts = [f"{reminders} reminder(s) today", f"{follow} follow-up(s)", f"{new_jobs} new job(s)"]
    if interviews:
        parts.append(f"{interviews} interview(s) in progress")
    return " · ".join(parts)


def key_days_left(settings: dict):
    try:
        return (date.fromisoformat(settings.get("key_expires", "")) - date.today()).days
    except ValueError:
        return None


def tick() -> None:
    load_dotenv(storage.ENV_FILE, override=True)  # picks up changes made in Settings
    data = storage.load()
    s, sched = data["settings"], data["scheduler"]
    now, today = datetime.now(), storage.today()

    try:
        client = core.get_client()
    except core.MissingKeyError:
        client = None

    # 1. Email check every 6 hours
    last_try = max(data.get("last_email_sync", ""), sched.get("last_email_attempt", ""))
    if client and s.get("auto_email_sync", True) and email_configured() \
            and _hours_since(last_try) >= EMAIL_EVERY_HOURS:
        mark(last_email_attempt=storage.now())  # at most every 6 hours, even if it fails
        try:
            log("Checking email...")
            run_email_sync(client)
            log("Email check done.")
        except anthropic.AuthenticationError:
            raise
        except Exception:
            log("Email check failed:\n" + traceback.format_exc())

    # 2. Daily job alert
    if client and s.get("job_alerts", True) and sched.get("last_job_alert") != today \
            and _after(s.get("job_alert_time", "07:30"), now):
        mark(last_job_alert=today)  # once a day, even if it fails
        try:
            log("Searching for new jobs...")
            run_job_alerts(client, s)
            log("Job search done.")
        except anthropic.AuthenticationError:
            raise
        except Exception:
            log("Job search failed:\n" + traceback.format_exc())

    # 3. Morning pop-up
    if s.get("notifications", True) and sched.get("last_notify") != today \
            and _after(s.get("notify_time", "08:30"), now):
        mark(last_notify=today)
        notify("Manu Agent - good morning!", morning_text(storage.load()))
        log("Morning notification sent.")

    # 4. API key expiry warning (7 days before)
    left = key_days_left(s)
    if left is not None and left <= 7 and sched.get("last_key_warn") != today:
        mark(last_key_warn=today)
        when = "today" if left == 0 else (f"in {left} days" if left > 0 else "already")
        notify("Manu Agent - API key", f"Your Claude API key expires {when}. Create a new one and add it in Settings.")
        if not sched.get("key_reminder_for") == s.get("key_expires"):
            add_reminder("Create a new Claude API key and paste it in Manu Agent > Settings",
                         max(today, (date.today() + timedelta(days=max(left - 1, 0))).isoformat()))
            mark(key_reminder_for=s.get("key_expires"))


def main() -> None:
    once = "--once" in sys.argv
    log("Manu Agent background helper started.")
    while True:
        try:
            tick()
        except anthropic.AuthenticationError:
            data = storage.load()
            if data["scheduler"].get("last_auth_warn") != storage.today():
                mark(last_auth_warn=storage.today())
                notify("Manu Agent", "Your Claude API key isn't working (it may have expired). "
                                     "Open Manu Agent > Settings to add a new key.")
            log("Claude API key was rejected.")
        except Exception:
            log("Unexpected error:\n" + traceback.format_exc())
        if once:
            break
        time.sleep(CHECK_EVERY_SECONDS)


if __name__ == "__main__":
    main()
