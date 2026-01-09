Pi deployment notes
====================

This document describes how to restore the `pl` project onto a fresh Raspberry Pi
after reinstalling the OS.

Prerequisites (on the Pi)
- Raspbian / Debian-like OS with Python 3.8+
- SSH access from your laptop
- Optional: `mjpg_streamer` build if you want the native UVC streamer

Recommended steps
1. Copy the packaged archive to the Pi (from your laptop):

   ```bash
   scp pl-deploy-*.tar.gz pi@<PI_IP>:/home/pi/
   ssh pi@<PI_IP>
   mkdir -p ~/pl
   tar -xzf pl-deploy-*.tar.gz -C ~/pl
   cd ~/pl
   ```

2. Create a Python virtual environment and install dependencies:

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install --upgrade pip
   pip install -r laptop/requirements.txt
   # if using yolov models, ensure torch + torchvision appropriate for your Pi
   ```

3. Make launcher executable and start the daemon:

   ```bash
   chmod +x pi/run_pi.sh
   ./pi/run_pi.sh
   tail -f ~/pl/logs/daemon.log
   ```

4. (Optional) Install mjpg_streamer for better performance:
   - Build `mjpg-streamer` from source as described in its repo and ensure the binary is at `pi/mjpg-streamer/mjpg-streamer-experimental/mjpg_streamer` or installed to `/usr/local/bin/mjpg_streamer`.

5. (Optional) Set up systemd (recommended for headless reliability):

   Copy `pi/daemon.service` to `/etc/systemd/system/` and enable:

   ```bash
   sudo cp pi/daemon.service /etc/systemd/system/daemon.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now daemon.service
   sudo journalctl -u daemon.service -f
   ```

Notes & troubleshooting
- If ports 8080 or 5000 are already in use, stop the process using them before starting the daemon.
- Always use `pi/run_pi.sh` as the canonical launcher (it handles env activation and logging).
