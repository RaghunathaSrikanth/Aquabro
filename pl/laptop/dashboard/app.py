from flask import Flask, render_template, Response
import queue, json
from flask import request, jsonify
import os, requests
import threading
import time

app = Flask(__name__)
events = queue.Queue()
MODE = {"state": "manual"}
SYSTEM_STATE = {"running": False}
DETECTION_COUNTS = {"total": 0, "session": 0}
STREAM_STATE = {"enabled": False}  # Control dashboard video stream
PI_API = os.environ.get("PI_API", "http://192.168.0.11:5000")

# Global variables for video streaming
vision_process = None
vision_running = False

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/events")
def sse():
    def stream():
        while True:
            data = events.get()
            yield f"data:{json.dumps(data)}\n\n"
    return Response(stream(), mimetype="text/event-stream")

def notify(data):
    events.put(data)


@app.route("/notify", methods=["POST"]) 
def notify_endpoint():
    data = request.get_json() or {}
    if data.get("type") == "detection":
        DETECTION_COUNTS["total"] += 1
        DETECTION_COUNTS["session"] += 1
    events.put(data)
    return jsonify({"status": "ok"})


@app.route("/set_mode", methods=["POST"]) 
def set_mode():
    body = request.get_json() or {}
    mode = body.get("mode")
    if mode not in ("manual", "autonomous"):
        return jsonify({"error": "invalid mode"}), 400
    MODE["state"] = mode
    events.put({"type": "mode", "mode": mode})
    return jsonify({"mode": mode})


@app.route("/mode", methods=["GET"]) 
def get_mode():
    return jsonify(MODE)


@app.route("/manual/motor/start", methods=["POST"]) 
def manual_motor_start():
    try:
        resp = requests.post(f"{PI_API}/motor/start", timeout=2)
        return jsonify(resp.json())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/manual/motor/stop", methods=["POST"]) 
def manual_motor_stop():
    try:
        resp = requests.post(f"{PI_API}/motor/stop", timeout=2)
        return jsonify(resp.json())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/start_system", methods=["POST"]) 
def start_system():
    global vision_process, vision_running
    try:
        # Start Pi daemon
        pi_response = requests.post(f"{PI_API}/system/start", timeout=5)
        
        # Start vision processing
        if not vision_running:
            import subprocess
            import sys
            vision_process = subprocess.Popen([sys.executable, "main.py"], 
                                            cwd=os.path.join(os.path.dirname(__file__), '..'))
            vision_running = True
        
        SYSTEM_STATE["running"] = True
        DETECTION_COUNTS["session"] = 0
        events.put({"type": "system", "status": "started"})
        return jsonify({"status": "System started", "pi_response": pi_response.json() if pi_response.status_code == 200 else None})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/stop_system", methods=["POST"]) 
def stop_system():
    global vision_process, vision_running
    try:
        # Stop Pi daemon
        pi_response = requests.post(f"{PI_API}/system/stop", timeout=5)
        
        # Stop vision processing
        if vision_process and vision_running:
            vision_process.terminate()
            vision_process = None
            vision_running = False
        
        SYSTEM_STATE["running"] = False
        events.put({"type": "system", "status": "stopped"})
        return jsonify({"status": "System stopped", "pi_response": pi_response.json() if pi_response.status_code == 200 else None})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/start_stream", methods=["POST"]) 
def start_stream():
    STREAM_STATE["enabled"] = True
    return jsonify({"status": "Stream started"})

@app.route("/stop_stream", methods=["POST"]) 
def stop_stream():
    STREAM_STATE["enabled"] = False
    return jsonify({"status": "Stream stopped"})

@app.route("/system_status", methods=["GET"]) 
def system_status():
    return jsonify({
        "running": SYSTEM_STATE["running"],
        "mode": MODE["state"],
        "detection_counts": DETECTION_COUNTS,
        "stream_enabled": STREAM_STATE["enabled"]
    })


@app.route("/video_feed")
def video_feed():
    def generate():
        import cv2
        import numpy as np
        import os
        
        while SYSTEM_STATE["running"] and STREAM_STATE["enabled"]:
            try:
                # Read saved detection frame
                if os.path.exists('c:/pl/latest_detection_frame.jpg'):
                    frame = cv2.imread('c:/pl/latest_detection_frame.jpg')
                    if frame is not None:
                        ret, buffer = cv2.imencode('.jpg', frame)
                        if ret:
                            yield (b'--frame\r\n'
                                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
                else:
                    # Show placeholder
                    placeholder = np.zeros((480, 640, 3), dtype=np.uint8)
                    cv2.putText(placeholder, 'No detection frame available', (100, 240), 
                               cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
                    ret, buffer = cv2.imencode('.jpg', placeholder)
                    if ret:
                        yield (b'--frame\r\n'
                               b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
            except Exception as e:
                # Error placeholder
                error_frame = np.zeros((480, 640, 3), dtype=np.uint8)
                cv2.putText(error_frame, 'Stream error', (200, 240), 
                           cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
                ret, buffer = cv2.imencode('.jpg', error_frame)
                if ret:
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
            
            time.sleep(0.1)
    
    return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route("/get_live_counts", methods=["GET"]) 
def get_live_counts():
    import sys
    import os
    # Add laptop directory to path
    laptop_dir = os.path.join(os.path.dirname(__file__), '..')
    if laptop_dir not in sys.path:
        sys.path.insert(0, laptop_dir)
    
    from database.db import get_live_counts, get_counts_by_date
    from datetime import date
    
    today = date.today().isoformat()
    live_counts = get_live_counts()
    today_counts = get_counts_by_date(today)
    
    return jsonify({
        "live_counts": [{"class": r[0], "count": r[1]} for r in live_counts],
        "today_counts": [{"class": r[0], "count": r[1]} for r in today_counts],
        "date": today
    })

@app.route("/manual/move", methods=["POST"]) 
def manual_move():
    body = request.get_json() or {}
    direction = body.get('direction')
    try:
        if direction == 'forward':
            resp = requests.post(f"{PI_API}/manual/forward", timeout=2)
        elif direction == 'left':
            resp = requests.post(f"{PI_API}/manual/left", timeout=2)
        elif direction == 'right':
            resp = requests.post(f"{PI_API}/manual/right", timeout=2)
        elif direction == 'back':
            resp = requests.post(f"{PI_API}/manual/back", timeout=2)
        elif direction == 'stop':
            resp = requests.post(f"{PI_API}/manual/stop", timeout=2)
        else:
            return jsonify({"error": "invalid direction"}), 400
        return jsonify(resp.json())
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/counts", methods=["GET"]) 
def counts_by_date():
    import sys
    import os
    # Add laptop directory to path
    laptop_dir = os.path.join(os.path.dirname(__file__), '..')
    if laptop_dir not in sys.path:
        sys.path.insert(0, laptop_dir)
    
    from database.db import get_counts_by_date
    target = request.args.get("date")
    if not target:
        return jsonify({"error": "date required (YYYY-MM-DD)"}), 400
    rows = get_counts_by_date(target)
    return jsonify({"date": target, "counts": [{"class": r[0], "count": r[1]} for r in rows]})
