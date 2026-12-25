#!/bin/bash
# Build script for loki_ax Swift CLI
# Compiles swift/loki_ax.swift → bin/loki-ax

set -e

SWIFT_FILE="swift/loki_ax.swift"
BIN_DIR="bin"
BINARY="loki-ax"

# Create bin directory if it doesn't exist
mkdir -p "$BIN_DIR"

# Compile with Swift
swiftc -O "$SWIFT_FILE" -o "$BIN_DIR/$BINARY" \
    -framework ApplicationServices \
    -framework AppKit

if [ $? -eq 0 ]; then
    echo "✅ Build successful: $BIN_DIR/$BINARY"
else
    echo "❌ Build failed"
    exit 1
fi
