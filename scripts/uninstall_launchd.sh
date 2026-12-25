#!/bin/bash
# Uninstall launchd agent for Loki HUD

set -e

LOKI_DIR="$(cd "$(dirname "$0")/.." && pwd)"
AGENT_PLIST="$HOME/Library/LaunchAgents/com.loki.assistant.plist"

# Unload the agent
launchctl unload "$AGENT_PLIST" 2>/dev/null || true

# Remove the plist
rm -f "$AGENT_PLIST"

echo "✅ Loki launchd agent uninstalled"
echo "   $AGENT_PLIST removed"