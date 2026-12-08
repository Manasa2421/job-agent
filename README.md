# 🤖 Manu Agent

A personal AI assistant app (Python + Claude API + Streamlit) with job-search superpowers.
It runs on your Mac in the background; open it in Chrome at http://localhost:8501.

## Features

**Assistant (like Claude)**
- Chat about anything, with replies that appear word by word
- Work keeps going in the background: switch pages, refresh or close the tab, and the answer is
  waiting when you come back (sidebar shows what Manu is working on; a pop-up when long work is done)
- Nothing is lost on refresh: every page and chat has its own web address, the browser's Back and
  Forward buttons work, and a new tab opens where you left off (open chat, interview, selected job,
  typed job description, message drafts, web search switch)
- Stop, retry and copy buttons; chat list grouped by date with search; warm light and dark theme
- Chat history: reopen past conversations from the sidebar
- Attach files in chat: PDFs, Word files, images, text
- Long-term memory of your skills, goals and preferences
- Optional web search; choice of Claude model (Sonnet 5.5 by default)

**Job search**
- Applications tracker grouped by interest, with a "This week" view
- Automatic tracking from Gmail confirmation, rejection and interview emails
- Daily job alerts (Data Engineer and AI Data Engineer first), scored against your resume,
  with visa sponsorship labels
- ATS check against any job description, with honest rewrite suggestions
- Tailored resume and cover letter as Word + PDF files
- Follow-up email writer, recruiter message writer (300-character LinkedIn notes)
- Recruiter tracker with LinkedIn data import (sent notes, accepts, replies, hiring now)
- Mock interviews with scores and feedback; company prep sheets
- Weekly report, skill gap tracker, Excel export
- Wishlist, reminders, daily update, morning pop-up on your Mac
- API key expiry warning, and key updates from Settings (no Terminal needed)

## Setup (Mac)
Double-click `Install-Manu-Agent.command` once. It moves the project to `~/manu-agent`, sets up
Python and starts two background services: the app and a background helper (`scheduler.py`).

After installing an update, double-click `Restart-Manu-Agent.command`.
To turn everything off, double-click `Stop-Manu-Agent.command`.

## Project structure
- `app.py` app entry point and sidebar; `nav.py` page addresses; `views/` one file per page
- `core.py` the agent brain (prompt, streaming, tool loop, model fallback)
- `tasks.py` background work that keeps running when you switch pages
- `.streamlit/config.toml` the look (colors, fonts)
- `scheduler.py` background helper (email check, daily job search, morning pop-up, key warning)
- `tools/` one file per feature; register new ones in `tools/__init__.py`
- `storage.py` saving data safely (file lock so the app and helper never clash)
- `scripts/services.sh` installs and restarts the background services
- `agent.py` terminal version
- `data/` your private data and `.env` your keys (never committed)
