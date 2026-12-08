#!/bin/bash
# ONE-TIME SETUP: Manu Agent runs quietly in the background whenever your Mac is on,
# so you can open it in Chrome anytime at http://localhost:8501 - just like a website.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/manu-agent"

echo ""
echo "🤖 Setting up Manu Agent to run in the background..."

# 1. Stop any Manu Agent that is already running
launchctl bootout "gui/$(id -u)/com.manu.agent" 2>/dev/null || true
launchctl bootout "gui/$(id -u)/com.manu.scheduler" 2>/dev/null || true
lsof -ti:8501 | xargs kill 2>/dev/null || true

# 2. Move the project out of the Desktop (macOS blocks background apps from reading the Desktop)
if [ "$SRC" != "$DEST" ]; then
  if [ -e "$DEST" ]; then
    echo "❌ A folder already exists at $DEST. Send Claude a screenshot of this message."
    exit 1
  fi
  echo "→ Moving your project to $DEST (your resume, jobs, key and Git history move with it)"
  mv "$SRC" "$DEST"
fi
cd "$DEST"

# 3. Fresh Python setup in the new location
echo "→ Setting up Python. This takes about a minute..."
rm -rf venv
python3 -m venv venv
./venv/bin/pip install -q -r requirements.txt

# 4. Background services: the app + the background helper (start at login, restart if they stop)
source "$DEST/scripts/services.sh"
install_services

# 5. Desktop shortcut that opens Manu Agent in your browser
cat > "$HOME/Desktop/Manu Agent.webloc" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict><key>URL</key><string>http://localhost:8501</string></dict></plist>
EOF

echo "→ Starting Manu Agent..."
sleep 8
open "http://localhost:8501"
echo ""
echo "✅ Done! Manu Agent now runs in the background."
echo "   Open it anytime: Chrome -> http://localhost:8501  (or double-click 'Manu Agent' on your Desktop)"
echo "   Your project now lives in: $DEST"
echo "   You can close this window."
