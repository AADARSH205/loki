#!/bin/bash
# Build script for Loki HUD app and all components
# Compiles Swift files, assembles dist/Loki.app bundle, signs if possible
# Usage: ./scripts/build_app.sh

set -e

LOKI_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SWIFT_DIR="$LOKI_DIR/swift"
BIN_DIR="$LOKI_DIR/bin"

# ── Create output directories ─────────────────────────────────────────────
mkdir -p "$BIN_DIR"

# ── 1. Build loki-ax (existing) ──────────────────────────────────────────
echo "🔨 Building loki-ax..."
SWIFT_AX_FILE="$SWIFT_DIR/loki_ax.swift"
if [ -f "$SWIFT_AX_FILE" ]; then
    swiftc -O "$SWIFT_AX_FILE" -o "$BIN_DIR/loki-ax" \
        -framework ApplicationServices \
        -framework AppKit
    echo "   ✅ loki-ax built"
else
    echo "   ⚠️  loki_ax.swift not found, skipping"
fi

# ── 2. Build loki-kill (existing) ────────────────────────────────────────
echo "🔨 Building loki-kill..."
SWIFT_KILL_FILE="$SWIFT_DIR/loki_kill.swift"
if [ -f "$SWIFT_KILL_FILE" ]; then
    swiftc -O "$SWIFT_KILL_FILE" -o "$BIN_DIR/loki-kill"
    echo "   ✅ loki-kill built"
else
    echo "   ⚠️  loki_kill.swift not found, skipping"
fi

# ── 3. Build Loki HUD app bundle at dist/Loki.app ───────────────────────
echo "🔨 Building Loki HUD app bundle..."
SWIFT_HUD_FILE="$SWIFT_DIR/LokiApp/main.swift"

if [ -f "$SWIFT_HUD_FILE" ]; then
    APP_BUNDLE="$LOKI_DIR/dist/Loki.app"

    # Remove any existing bundle
    rm -rf "$APP_BUNDLE"

    # Create bundle structure
    mkdir -p "$APP_BUNDLE/Contents/MacOS"
    mkdir -p "$APP_BUNDLE/Contents/Resources"

    # Compile main.swift directly into the bundle executable
    # main.swift ends with top-level AppKit boot code (NSApplication.run)
    # so Swift treats it as the implicit entry point — no @main needed.
    echo "   🔧 Compiling Swift HUD app..."
    swiftc -O "$SWIFT_HUD_FILE" \
        -o "$APP_BUNDLE/Contents/MacOS/Loki" \
        -framework Cocoa -framework Foundation
    echo "   ✅ Loki binary built: $APP_BUNDLE/Contents/MacOS/Loki"

    # Copy AX and kill binaries into the bundle
    if [ -f "$BIN_DIR/loki-ax" ]; then
        cp "$BIN_DIR/loki-ax" "$APP_BUNDLE/Contents/MacOS/loki-ax"
        chmod +x "$APP_BUNDLE/Contents/MacOS/loki-ax"
    fi
    if [ -f "$BIN_DIR/loki-kill" ]; then
        cp "$BIN_DIR/loki-kill" "$APP_BUNDLE/Contents/MacOS/loki-kill"
        chmod +x "$APP_BUNDLE/Contents/MacOS/loki-kill"
    fi

    # Create Info.plist with LSUIElement=true
    cat > "$APP_BUNDLE/Contents/Info.plist" << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key>
    <string>Loki</string>
    <key>CFBundleIdentifier</key>
    <string>com.loki.hud</string>
    <key>CFBundleName</key>
    <string>Loki</string>
    <key>CFBundleShortVersionString</key>
    <string>0.1.0</string>
    <key>CFBundleVersion</key>
    <string>0.1.0</string>
    <key>LSUIElement</key>
    <true/>
    <key>NSAppleEventsUsageDescription</key>
    <string>Loki uses AppleEvents for inter-process communication.</string>
    <key>NSMicrophoneUsageDescription</key>
    <string>Loki uses the microphone for voice input and listening.</string>
</dict>
</plist>
EOF
    echo "   ✅ Info.plist configured with LSUIElement=true"

    # Codesign ad-hoc
    codesign --sign - --force "$APP_BUNDLE" 2>/dev/null && \
        echo "   ✅ App bundle signed (ad-hoc)" || \
        echo "   ⚠️  Codesign skipped (no cert available)"

    echo ""
    echo "📦 App bundle: $APP_BUNDLE"
else
    echo "   ⚠️  swift/LokiApp/main.swift not found, skipping HUD build"
fi

echo ""
echo "🎉 Build complete!"
echo "   bin/loki-ax      - AX CLI"
echo "   bin/loki-kill    - Kill switch"
echo "   dist/Loki.app    - macOS app bundle (LSUIElement, self-signed)"