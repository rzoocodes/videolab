#!/bin/zsh
# Start the live cricket stream for a match:   ./live.sh <cricbuzz live score url>
# Replaces any stream already running, so the same command switches to a new match.
# OBS keeps pointing at http://127.0.0.1:8020/ and picks up the new match by itself.
cd "$(dirname "$0")"
url="$1"
if [[ "$url" != *cricbuzz.com/* ]]; then
  echo "Give the match's Cricbuzz live score link, e.g."
  echo "  ./live.sh https://www.cricbuzz.com/live-cricket-scores/151363/eng-vs-aus-4th-t20i-england-tour-of-australia-2026"
  exit 1
fi
if pgrep -f "videolab(\.cli)? -p cricket live" >/dev/null; then
  echo "Stopping the stream that's already running..."
  pkill -f "videolab(\.cli)? -p cricket live"; sleep 2
fi
[[ -z "$ANTHROPIC_API_KEY" ]] && echo "Note: ANTHROPIC_API_KEY isn't set, so commentary uses the built-in lines (run: export ANTHROPIC_API_KEY=...)"
export PYTHONUNBUFFERED=1
exec .venv/bin/videolab -p cricket live "$url" --no-browser
