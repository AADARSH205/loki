#!/bin/bash
# Deploy script: builds the app, copies to /Applications, verifies codesign, and opens
# Usage: ./scripts/deploy_app.sh

set -e

LOKI_DIR="$(cd "$(dirname "$0")/.." && pwd)"
DIST_DIR="$LOKI_DIR/dist"
APP_PATH="/Applications/Loki.app"

echo "🔨 Building app..."
# Run the build script
./scripts/build_app.sh

echo ""
echo "📦 Copying dist/Loki.app to /Applications..."
# Remove existing app if present
if [ -d "$APP_PATH" ]; then
    rm -rf "$APP_PATH"
fi

# Kill any running Loki instance before copy
pkill -f "Loki.app" 2>/dev/null || true
sleep 0.5

# Copy the built app to Applications
cp -R "$DIST_DIR/Loki.app" "$APP_PATH"
echo "   ✅ Copied to $APP_PATH"

echo ""
echo "⏳ Waiting for HUD socket to be ready..."
# Wait up to 3s for ~/.loki/hud.sock to appear
for i in $(seq 1 30); do
    if [ -S "$HOME/.loki/hud.sock" ]; then
        echo "   ✅ HUD socket ready"
        break
    fi
    if [ $i -eq 30 ]; then
        echo "   ⚠️  HUD socket not ready after 3s, continuing anyway"
    fi
    sleep 0.1
done

echo ""
echo "🔍 Verifying codesign..."
# Verify the signed app
if [ -d "$APP_PATH" ]; then
    VERIFY_OUTPUT=$(codesign --verify --deep --strict "$APP_PATH" 2>&1)
    VERIFY_EXIT=$?
    
    if [ $VERIFY_EXIT -eq 0 ]; then
        echo "   ✅ codesign --verify --deep --strict: PASS"
    else
        echo "   ❌ codesign --verify --deep --strict: FAIL"
        echo "   Details: $VERIFY_OUTPUT"
    fi
else
    echo "   ❌ /Applications/Loki.app does not exist after copy"
    exit 1
fi

echo ""
echo "🚀 Opening /Applications/Loki.app..."
# Open the app (starts it, which creates ~/.loki/hud.sock via its socket server)
open "$APP_PATH"

echo ""
echo "✅ Deploy complete! Loki app is now at /Applications/Loki.app"