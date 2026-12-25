#!/bin/bash
# Build script for Loki HUD app and all components
# Compiles Swift files, assembles dist/Loki.app bundle, signs if possible
# Usage: ./scripts/build_app.sh

set -e

LOKI_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SWIFT_DIR="$LOKI_DIR/swift"
BIN_DIR="$LOKI_DIR/bin"
DIST_DIR="$LOKI_DIR/dist"

# ── Create output directories ─────────────────────────────────────────────
mkdir -p "$BIN_DIR"
mkdir -p "$DIST_DIR/Contents/MacOS"
mkdir -p "$DIST_DIR/Contents/Resources"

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
SWIFT_KILL_FILE="$SWIFT_DIR/scripts/loki_kill.swift"
if [ -f "$SWIFT_KILL_FILE" ]; then
    swiftc -O "$SWIFT_KILL_FILE" -o "$BIN_DIR/loki-kill"
    echo "   ✅ loki-kill built"
else
    echo "   ⚠️  loki_kill.swift not found, skipping"
fi

# ── 3. Build loki-hud (new) ──────────────────────────────────────────────
echo "🔨 Building Loki HUD..."
SWIFT_HUD_FILE="$SWIFT_DIR/LokiApp/main.swift"
if [ -f "$SWIFT_HUD_FILE" ]; then
    echo "   🔧 Compiling SwiftUI HUD..."
    
    # Compile main.swift as an object (no @main needed here)
    swiftc -c -O -parse-as-library "$SWIFT_HUD_FILE" \
        -o "$DIST_DIR/main_lib.o" \
        -framework Cocoa -framework Foundation -framework SwiftUI
    
    # Create a simple Cocoa entry point that calls NSApplicationMain
    cat > "$DIST_DIR/loki_entry.m" << 'ENTRYM'
#import <Cocoa/Cocoa.h>
int main(int argc, char *argv[]) {
    return NSApplicationMain(argc, argv);
}
ENTRYM

    # Link object + entry point into executable
    swiftc -O "$DIST_DIR/loki_entry.m" "$DIST_DIR/main_lib.o" -o "$BIN_DIR/loki-hud" \
        -framework Cocoa -framework Foundation -framework SwiftUI
    echo "   ✅ loki-hud binary built: $BIN_DIR/loki-hud"

    # ── 3b. Create Info.plist for app bundle ─────────────────────────────
    cat > "$DIST_DIR/Contents/Info.plist" << 'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>Loki</string>
    <key>CFBundleVersion</key><string>0.1.0</string>
    <key>CFBundleShortVersionString</key><string>0.1.0</string>
    <key>CFBundleIdentifier</key><string>com.loki.hud</string>
    <key>CFBundleExecutable</key><string>Loki</string>
    <key>LSUIElement</key><true/>
    <key>NSMicrophoneUsageDescription</key><string>
Loki uses the microphone for voice input and listening.
    </string>
    <key>NSAppleEventsUsageDescription</key><string>
Loki uses AppleEvents for inter-process communication.
    </string>
</dict>
</plist>
PLIST
    echo "   ✅ Info.plist created"

    # ── 3c. Copy executable into app bundle ──────────────────────────────
    cp "$BIN_DIR/loki-hud" "$DIST_DIR/Contents/MacOS/Loki"
    chmod +x "$DIST_DIR/Contents/MacOS/Loki"
    echo "   ✅ Executable copied to bundle"

    echo "   ✅ App bundle staging created at $DIST_DIR/Contents"
else
    echo "   ⚠️  swift/LokiApp/main.swift not found, skipping HUD build"
fi

# ── 4. Sign the app bundle if possible ────────────────────────────────────
echo "🔏 Signing dist/Loki.app..."

APP_BUNDLE="$DIST_DIR/Loki.app"
# Create proper bundle: dist/Loki.app/Contents/{Info.plist, MacOS, Resources}
if [ -d "$DIST_DIR/Contents" ] && [ ! -d "$APP_BUNDLE/Contents" ]; then
    mkdir -p "$APP_BUNDLE"
    mv "$DIST_DIR/Contents" "$APP_BUNDLE/Contents"
fi

if [ -d "$APP_BUNDLE" ]; then
    # Try ad-hoc signing first
    if codesign --force --deep --sign - "$APP_BUNDLE" 2>/dev/null; then
        echo "   ✅ Ad-hoc signing successful"
    else
        # Try to find LokiDevCert in Keychain
        CERT_NAME="LokiDevCert"
        CERT_FOUND=$(security find-identity -v -p codesigning 2>/dev/null | grep "$CERT_NAME" || true)
        if [ -n "$CERT_FOUND" ]; then
            codesign --force --deep --sign "$CERT_NAME" "$APP_BUNDLE"
            echo "   ✅ Signing with Keychain cert: $CERT_NAME"
        else
            echo "   ⚠️  No signing cert found — ad-hoc signing only"
            echo "   📋 To create LokiDevCert, run:"
            echo "   security add-trusted-cert -d -r trustRoot /path/to/cert"
        fi
    fi
else
    echo "   ⚠️  dist/Loki.app not found, skipping signing"
fi

# ── 5. Add dist/ to .gitignore ──────────────────────────────────────────
if ! grep -q "^dist/" "$LOKI_DIR/.gitignore" 2>/dev/null; then
    echo "dist/" >> "$LOKI_DIR/.gitignore"
    echo "   ✅ Added dist/ to .gitignore"
fi

echo ""
echo "🎉 Build complete!"
echo "   bin/loki-ax    - existing AX CLI"
echo "   bin/loki-kill  - existing kill switch"
echo "   bin/loki-hud   - new HUD app"
echo "   dist/Loki.app  - macOS bundle (if built)"
echo ""
echo "   To verify signing: codesign --verify dist/Loki.app"
