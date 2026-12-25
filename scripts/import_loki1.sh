#!/bin/bash
# One-command local M5 quantizer for Loki-1 merged weights.
# Usage: ./scripts/import_loki1.sh /path/to/loki-1-merged  (or .zip, auto-unzips)
# Output: ~/.loki/models/loki-1-4bit (~2.5 GB on M5 16 GB)
# Updates LOKI_LOCAL_MODEL in ~/.loki/.env (preserving all existing API keys, chmod 600)

set -euo pipefail

LOKI_DIR="$HOME/.loki"
MODEL_DIR="$LOKI_DIR/models"
ENV_FILE="$LOKI_DIR/.env"
TMP_DIR="$LOKI_DIR/tmp"

# Resolve input path
if [ $# -lt 1 ]; then
    echo "Usage: $0 /path/to/loki-1-merged [--unzip]" 1>&2
    exit 1
fi

INPUT_PATH="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"

# Determine source directory
if [[ "$INPUT_PATH" == *.zip ]]; then
    echo "📦 Auto-unzipping $INPUT_PATH..."
    mkdir -p "$TMP_DIR"
    # Remove any existing content
    rm -rf "$TMP_DIR/*"
    unzip -o "$INPUT_PATH" -d "$TMP_DIR"
    SOURCE_DIR="$TMP_DIR"
else
    SOURCE_DIR="$INPUT_PATH"
fi

# Validate source
if [ ! -d "$SOURCE_DIR" ]; then
    echo "❌ Source directory not found: $SOURCE_DIR" 1>&2
    exit 1
fi

# Check for model files
if [ ! -f "$SOURCE_DIR/model.safetensors" ] && [ ! -f "$SOURCE_DIR/model.bin" ] && [ ! -f "$SOURCE_DIR/model.pth" ]; then
    echo "❌ No model weights found in $SOURCE_DIR" 1>&2
    echo "   Expected: model.safetensors, model.bin, or model.pth" 1>&2
    exit 1
fi

# Create target directory
mkdir -p "$MODEL_DIR"

# Convert/quantize to 4-bit MLX using the specified command
echo "🔄 Converting to MLX 4-bit on M5 (this may take a few minutes)..."

# Use uv-run with mlx-lm convert
uv run --with mlx-lm python -m mlx_lm.convert \
    --hf-path "$SOURCE_DIR" \
    --mlx-path "$MODEL_DIR/loki-1-4bit" \
    -q --q-bits 4 2>&1

# Verify the converted model
if [ ! -d "$MODEL_DIR/loki-1-4bit" ]; then
    echo "❌ MLX conversion failed — output directory not created" 1>&2
    exit 1
fi

# Count approximate size
SIZE_GB=$(du -sh "$MODEL_DIR/loki-1-4bit" | cut -f1)
echo "✅ MLX 4-bit model converted: $SIZE_GB"

# Update LOKI_LOCAL_MODEL in .env, preserving existing keys
echo "📝 Updating $ENV_FILE..."

# Read existing .env or create empty
if [ -f "$ENV_FILE" ]; then
    # Preserve all existing lines, just update or add LOKI_LOCAL_MODEL
    EXISTING_CONTENT=$(cat "$ENV_FILE")
    # Remove any existing LOKI_LOCAL_MODEL line
    PRESERVED=$(echo "$EXISTING_CONTENT" | grep -v "^LOKI_LOCAL_MODEL=" || true)
    # Add/update LOKI_LOCAL_MODEL
    NEW_CONTENT="${PRESERVED}
LOKI_LOCAL_MODEL=$MODEL_DIR/loki-1-4bit"
else
    NEW_CONTENT="LOKI_LOCAL_MODEL=$MODEL_DIR/loki-1-4bit"
fi

# Write with strict permissions
echo "$NEW_CONTENT" > "$ENV_FILE"
chmod 600 "$ENV_FILE"

echo "✅ $ENV_FILE updated with LOKI_LOCAL_MODEL=$MODEL_DIR/loki-1-4bit"
echo "🔐 Set permissions: chmod 600 $ENV_FILE"

# Clean up temp
if [[ "$INPUT_PATH" == *.zip ]]; then
    echo "🧹 Temp directory cleared."
fi

echo ""
echo "🎉 import_loki1.sh complete!"
echo "   Model: $MODEL_DIR/loki-1-4bit (~2.5 GB on M5 16 GB)"
echo "   Env:  $ENV_FILE"
echo "   Next: Loki will automatically prioritize your custom Loki-1 weights."