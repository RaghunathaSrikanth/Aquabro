#!/usr/bin/env bash
set -euo pipefail

# Single launcher for Pi: activates venv and runs consolidated daemon.py
BASE="$HOME/Desktop/pl"
cd "$BASE"

# activate venv if present
if [ -f "$BASE/venv/bin/activate" ]; then
  # shellcheck disable=SC1091
  source "$BASE/venv/bin/activate"
fi

echo "Stopping any existing daemon processes (if running)"
pkill -f daemon.py || true

LOGDIR="$BASE/logs"
mkdir -p "$LOGDIR"

echo "Starting consolidated daemon (daemon.py)"
nohup python pi/daemon.py >"$LOGDIR/daemon.log" 2>&1 &
echo "daemon PID: $!"

echo "Logs: $LOGDIR"
echo "Stream URL (mjpg/http): http://$(hostname -I | awk '{print $1}'):8080/"
echo "API URL: http://$(hostname -I | awk '{print $1}'):5000/health"
echo "Done. Use 'ps aux | grep daemon.py' or 'tail -f $LOGDIR/daemon.log' to inspect."
