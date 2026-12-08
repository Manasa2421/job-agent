#!/bin/bash
# Turns OFF Manu Agent and its background helper (your data and project are kept).
# To turn them back on later, double-click Restart-Manu-Agent.command.
for LABEL in com.manu.agent com.manu.scheduler; do
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null
  rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
done
echo "⏹️  Manu Agent is turned off. Your data is safe in this folder."
