#!/usr/bin/env bash
# Create a portable tarball of the project suitable for copying to a fresh Pi
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
OUTDIR="$HERE/dist"
mkdir -p "$OUTDIR"
TS=$(date +%Y%m%d-%H%M%S)
OUT="$OUTDIR/pl-deploy-$TS.tar.gz"

echo "Packaging $HERE → $OUT"

# exclude common dev files, venvs, logs and large build dirs
tar --exclude='./venv' \
    --exclude='./*/venv' \
    --exclude='./logs' \
    --exclude='*.pyc' \
    --exclude='__pycache__' \
    --exclude='./pi/mjpg-streamer' \
    -czf "$OUT" -C "$HERE" .

echo "Created: $OUT"
echo "Copy to Pi with: scp $OUT pi@<PI_IP>:/home/pi/ && ssh pi@<PI_IP> 'tar -xzf /home/pi/$(basename $OUT) -C /home/pi/pl && cd /home/pi/pl && ./pi/run_pi.sh'"

exit 0
