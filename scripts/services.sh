#!/bin/bash
# Shared by Install-Manu-Agent.command and Restart-Manu-Agent.command.
# Writes the two background services and (re)starts them:
#   com.manu.agent     - the app at http://localhost:8501
#   com.manu.scheduler - the background helper (email check, daily jobs, morning pop-up, key warning)
# Expects: DEST = the project folder (with venv inside).

USER_ID="$(id -u)"
LA="$HOME/Library/LaunchAgents"
LOGS="$HOME/Library/Logs"

write_plist() { # label plist_path log_path program_args_xml
  cat > "$2" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$1</string>
  <key>ProgramArguments</key>
  <array>
$4
  </array>
  <key>WorkingDirectory</key><string>$DEST</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>StandardOutPath</key><string>$3</string>
  <key>StandardErrorPath</key><string>$3</string>
</dict>
</plist>
EOF
}

start_service() { # label plist_path
  launchctl bootout "gui/$USER_ID/$1" 2>/dev/null || true
  for attempt in 1 2 3 4 5 6; do
    sleep 1
    if launchctl bootstrap "gui/$USER_ID" "$2" 2>/dev/null; then
      return 0
    fi
  done
  echo "⚠️  Could not start $1. Send Claude a screenshot of this window."
  return 1
}

install_services() {
  mkdir -p "$LA" "$LOGS"
  write_plist "com.manu.agent" "$LA/com.manu.agent.plist" "$LOGS/manu-agent.log" "    <string>$DEST/venv/bin/python</string>
    <string>-m</string><string>streamlit</string><string>run</string><string>app.py</string>
    <string>--server.headless</string><string>true</string>
    <string>--server.port</string><string>8501</string>
    <string>--server.address</string><string>localhost</string>
    <string>--browser.gatherUsageStats</string><string>false</string>"
  write_plist "com.manu.scheduler" "$LA/com.manu.scheduler.plist" "$LOGS/manu-scheduler.log" "    <string>$DEST/venv/bin/python</string>
    <string>scheduler.py</string>"
  # Stop a Manu Agent started by hand (Start-Job-Agent.command), if any
  lsof -ti:8501 | xargs kill 2>/dev/null || true
  start_service "com.manu.agent" "$LA/com.manu.agent.plist" && \
  start_service "com.manu.scheduler" "$LA/com.manu.scheduler.plist"
}
