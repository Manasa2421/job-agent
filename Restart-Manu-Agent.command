#!/bin/bash
# Use after installing an update: installs anything new, then restarts Manu Agent and its background helper.
DEST="$(cd "$(dirname "$0")" && pwd)"
cd "$DEST" || exit 1
if [ ! -x "$DEST/venv/bin/python" ]; then
  echo "Manu Agent isn't installed yet. Double-click Install-Manu-Agent.command first."
  exit 1
fi
echo ""
echo "🔄 Updating Manu Agent..."
echo "→ Installing anything new (about 1 minute)..."
if ! ./venv/bin/pip install -q -r requirements.txt; then
  echo "❌ Installing failed. Check your internet connection and double-click this file again."
  exit 1
fi
source "$DEST/scripts/services.sh"
echo "→ Restarting Manu Agent and its background helper..."
install_services || exit 1
sleep 8
open "http://localhost:8501"
echo ""
echo "✅ Manu Agent is updated and running. You can close this window."
