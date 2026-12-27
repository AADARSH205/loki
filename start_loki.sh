#!/usr/bin/env zsh
# ==============================================================================
# Loki One-Click macOS Launcher (Ollama + VoiceStudio + Loki on port 3000)
# Usage:
#   ./start_loki.sh              Start Ollama, VoiceStudio, and Loki + open browser
#   ./start_loki.sh --stop       Stop Loki (port 3000) cleanly
#   ./start_loki.sh --install    Create clickable "Start Loki.app" & "Stop Loki.app" on Desktop
# ==============================================================================

set -euo pipefail

# Ensure Apple Silicon Homebrew & Node paths are available even when launched from Dock/Finder
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.nvm/versions/node/$(ls "$HOME/.nvm/versions/node" 2>/dev/null | tail -n 1)/bin:$PATH"

LOKI_DIR="${LOKI_DIR:-$HOME/Desktop/loki}"
LOG_DIR="/tmp/loki-logs"
PID_FILE="$LOG_DIR/loki.pid"
LOKI_URL="http://localhost:3000/network"

mkdir -p "$LOG_DIR"

stop_loki() {
  echo "Stopping Loki on port 3000..."
  if [[ -f "$PID_FILE" ]]; then
    local pid
    pid=$(cat "$PID_FILE")
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
    fi
    rm -f "$PID_FILE"
  fi
  # Also free port 3000 if a child Next.js worker is still listening
  local port_pids
  port_pids=$(lsof -ti tcp:3000 2>/dev/null || true)
  if [[ -n "$port_pids" ]]; then
    echo "$port_pids" | xargs kill -9 2>/dev/null || true
  fi
  osascript -e 'display notification "Loki server stopped." with title "Loki AI"' 2>/dev/null || true
  echo "Done."
}

install_desktop_apps() {
  local script_path="$LOKI_DIR/start_loki.sh"
  chmod +x "$script_path"

  osacompile -o "$HOME/Desktop/Start Loki.app" -e "do shell script \"'$script_path' > /tmp/loki-logs/launcher.log 2>&1 &\""
  osacompile -o "$HOME/Desktop/Stop Loki.app"  -e "do shell script \"'$script_path' --stop > /tmp/loki-logs/stop.log 2>&1\""

  echo "Created clickable macOS apps:"
  echo "  - $HOME/Desktop/Start Loki.app  (drag to Dock or open from Spotlight)"
  echo "  - $HOME/Desktop/Stop Loki.app"
  osascript -e 'display notification "Created Start Loki.app & Stop Loki.app on Desktop." with title "Loki AI"' 2>/dev/null || true
}

start_all() {
  # 1. Start Ollama if not already listening on 11434
  if ! curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    echo "Starting Ollama..."
    if [[ -d "/Applications/Ollama.app" ]]; then
      open -g -a "Ollama"
    else
      nohup ollama serve >"$LOG_DIR/ollama.log" 2>&1 &
    fi
    for _ in {1..20}; do
      curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && break
      sleep 0.5
    done
  else
    echo "Ollama already running on port 11434."
  fi

  # 2. Start VoiceStudio in background if installed and not already listening on 8000
  if ! curl -sf http://127.0.0.1:8000/health >/dev/null 2>&1; then
    if [[ -d "/Applications/VoiceStudio.app" ]]; then
      echo "Starting VoiceStudio..."
      open -g -a "VoiceStudio"
    else
      echo "VoiceStudio.app not found in /Applications (Loki will use macOS 'say' fallback)."
    fi
  else
    echo "VoiceStudio already running on port 8000."
  fi

  # 3. Start Loki Next.js production server on port 3000
  if ! curl -sf http://127.0.0.1:3000 >/dev/null 2>&1; then
    if [[ ! -d "$LOKI_DIR" ]]; then
      osascript -e "display alert \"Loki folder not found\" message \"Expected project at $LOKI_DIR\"" 2>/dev/null || true
      exit 1
    fi
    cd "$LOKI_DIR"
    if [[ ! -d ".next" ]]; then
      echo "Building Loki (.next missing)..."
      npm run build >"$LOG_DIR/build.log" 2>&1
    fi
    echo "Starting Loki on port 3000..."
    nohup npm run start >"$LOG_DIR/loki.log" 2>&1 &
    echo $! > "$PID_FILE"

    for _ in {1..40}; do
      curl -sf http://127.0.0.1:3000 >/dev/null 2>&1 && break
      sleep 0.5
    done
  else
    echo "Loki already running on port 3000."
  fi

  # 4. Open Loki in default browser and send macOS notification
  open "$LOKI_URL"
  osascript -e 'display notification "Ollama, VoiceStudio, and Loki are ready." with title "Loki AI"' 2>/dev/null || true
  echo "Loki is live at $LOKI_URL (logs: $LOG_DIR)"
}

case "${1:-}" in
  --stop)
    stop_loki
    ;;
  --install)
    install_desktop_apps
    ;;
  *)
    start_all
    ;;
esac
