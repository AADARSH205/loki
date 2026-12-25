#!/bin/bash
# Install launchd agent for Loki HUD
# Ensures $PATH is set so uv, opencode, and python3 are always found

set -e

LOKI_DIR="$(cd "$(dirname "$0")/.." && pwd)"
AGENT_PLIST="$HOME/Library/LaunchAgents/com.loki.assistant.plist"

# Create the plist content
cat > "$AGENT_PLIST" << 'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>com.loki.assistant</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/env</string>
        <string>PATH=/usr/local/bin:/usr/bin:/bin:/Users/patilpandurang/.local/bin:/Users/patilpandurang/.nvm/versions/node/v20.12.0/bin:/Users/patilpandurang/Library/Python/3.14/bin</string>
        <string>uv</string>
        <string>run</string>
        <string>loki</string>
        <string>hud</string>
        <string>run</string>
    </array>
    <key>StartInterval</key><integer>30</integer>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key><false/>
</dict>
PLIST

# Set proper permissions
chmod 644 "$AGENT_PLIST"

# Load the agent
launchctl load "$AGENT_PLIST"

echo "✅ Loki launchd agent installed at $AGENT_PLIST"
echo "   It will run `uv run loki hud run` every 30 seconds."
echo "   To manually start: launchctl start com.loki.assistant"