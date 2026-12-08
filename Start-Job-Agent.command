#!/bin/bash
# Opens Manu Agent. If it already runs in the background, this just opens your browser.
cd "$(dirname "$0")"
if launchctl print "gui/$(id -u)/com.manu.agent" >/dev/null 2>&1; then
  open "http://localhost:8501"; exit 0
fi
source venv/bin/activate
echo "Starting Manu Agent... (keep this window open; close it to stop Manu Agent)"
(sleep 4 && open http://localhost:8501) &
streamlit run app.py --server.headless true --server.address localhost --browser.gatherUsageStats false
