Overview

This project runs vision-based detection/tracking on a laptop and controls Raspberry Pi motors/sensors via a small Pi API.

Key pieces:
- `main.py`: vision loop. Detects objects with YOLOv5, tracks with SORT, finalizes when object crosses ROI and inserts into DB. Posts events to dashboard.
- `dashboard/app.py`: Flask dashboard with SSE, mode control, manual motor endpoints and date-wise counts endpoint.
- `database/db.py` + `schema.sql`: sqlite DB with `classes`, `detections`, `daily_count`.
- `pi/`: Raspberry Pi API and GPIO helpers (`api_server.py`, `motor_control.py`, `ultrasonic.py`).

Quick start (laptop)

1. Create virtualenv and install requirements:

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

2. Initialize DB (run SQL once):

```bash
python -c "import sqlite3;print('Run schema')"
# or use sqlite3 to execute database/schema.sql
```

3. Run dashboard:

```bash
export FLASK_APP=laptop/dashboard/app.py
flask run --host=0.0.0.0
```

4. Configure `main.py` constants `CAP_SOURCE` and `DASHBOARD_API` and run:

```bash
python laptop/main.py
```

Pi setup

- Set `PI_API` environment variable on dashboard host to the Pi API URL (e.g. `http://192.168.x.y:5000`).
- Run `pi/api_server.py` on the Pi to expose GPIO controls.

Notes

- This change fixes mapping of detections to tracks using IoU and adds mode control and SSE notifications.
- You should update `CAP_SOURCE`, `PI_IP`, and `LAPTOP_IP` placeholders.
- For production, secure APIs and add retries, logging, and a background DB writer queue.
