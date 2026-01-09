#!/usr/bin/env python3
"""Pi daemon: single-file service combining motor control, ultrasonic sensors,
API server and optional MJPEG streaming (uses mjpg_streamer if available,
otherwise starts an internal MJPEG HTTP stream).

Run: python daemon.py
"""
import os
import time
import threading
import subprocess
import socket
from datetime import datetime

try:
    from flask import Flask, jsonify, request, Response
except Exception:
    raise

try:
    import RPi.GPIO as GPIO
    GPIO.setwarnings(False)
    _HAS_GPIO = True
except Exception:
    _HAS_GPIO = False
    class _MockGPIO:
        BCM = BOARD = OUT = IN = None
        def setmode(self, *a, **k): pass
        def setup(self, *a, **k): pass
        def output(self, *a, **k): pass
        def PWM(self, *a, **k):
            class P:
                def start(self, *a, **k): pass
                def ChangeDutyCycle(self, *a, **k): pass
                def stop(self, *a, **k): pass
            return P()
        def cleanup(self): pass
    GPIO = _MockGPIO()

import cv2

# --- configuration ---
MOTORS = {
    "conveyor_left": {"in1": 17, "in2": 18, "en": 13, "invert": False},
    "conveyor_right": {"in1": 16, "in2": 12, "en": 25, "invert": True},
    "movement_left": {"in1": 19, "in2": 20, "en": 26, "invert": False},
    "movement_right": {"in1": 21, "in2": 4,  "en": 10, "invert": True}
}

ULTRASONIC_SENSORS = {
    "front": (23, 24),
    "left": (27, 22),
    "right": (5, 6)
}

PWM_FREQ = 1000
LOGDIR = os.path.join(os.path.dirname(__file__), '..', 'logs')
os.makedirs(LOGDIR, exist_ok=True)

# --- motor setup ---
GPIO.setmode(GPIO.BCM)
for m in MOTORS.values():
    GPIO.setup(m['in1'], GPIO.OUT)
    GPIO.setup(m['in2'], GPIO.OUT)
    GPIO.setup(m['en'], GPIO.OUT)

_pwms = {name: GPIO.PWM(m['en'], PWM_FREQ) for name, m in MOTORS.items()}
for p in _pwms.values():
    p.start(0)

def _set_motor_dir(name, forward: bool):
    m = MOTORS[name]
    if m.get('invert', False):
        forward = not forward
    GPIO.output(m['in1'], 1 if forward else 0)
    GPIO.output(m['in2'], 0 if forward else 1)

def _stop_motor(name):
    m = MOTORS[name]
    GPIO.output(m['in1'], 0)
    GPIO.output(m['in2'], 0)
    _pwms[name].ChangeDutyCycle(0)

def set_motor(name, speed:int):
    if name not in MOTORS:
        raise ValueError('unknown motor')
    speed = max(-100, min(100, int(speed)))
    print(f"Setting motor {name} to speed {speed}")
    if speed == 0:
        _stop_motor(name)
        return
    forward = speed > 0
    duty = abs(speed)
    _set_motor_dir(name, forward)
    _pwms[name].ChangeDutyCycle(duty)
    print(f"Motor {name}: direction={'forward' if forward else 'reverse'}, duty={duty}%")

def set_conveyor(speed:int):
    set_motor('conveyor_left', speed)
    set_motor('conveyor_right', speed)

def stop_conveyor():
    set_conveyor(0)

def set_movement(speed:int):
    set_motor('movement_left', speed)
    set_motor('movement_right', speed)

def stop_movement():
    set_movement(0)

def emergency_stop():
    for n in list(MOTORS.keys()):
        _stop_motor(n)

# --- ultrasonic ---
for trig, echo in ULTRASONIC_SENSORS.values():
    GPIO.setup(trig, GPIO.OUT)
    GPIO.setup(echo, GPIO.IN)

import time

def get_distance(trig, echo):
    GPIO.output(trig, True)
    time.sleep(0.00001)
    GPIO.output(trig, False)
    start = time.time()
    timeout = start + 0.02
    while GPIO.input(echo) == 0 and time.time() < timeout:
        start = time.time()
    end = start
    timeout = time.time() + 0.02
    while GPIO.input(echo) == 1 and time.time() < timeout:
        end = time.time()
    return (end - start) * 17150

def read_all():
    out = {}
    for k, (trig, echo) in ULTRASONIC_SENSORS.items():
        try:
            out[k] = round(get_distance(trig, echo), 2)
        except Exception:
            out[k] = None
    return out

# --- TCP compatibility server (simple text commands) ---
def _do_forward(speed=60):
    set_movement(speed)

def _do_left(speed=60):
    # left turn: left wheel reverse, right wheel forward
    set_motor('movement_left', -abs(speed))
    set_motor('movement_right', abs(speed))

def _do_right(speed=60):
    set_motor('movement_left', abs(speed))
    set_motor('movement_right', -abs(speed))

def _do_stop():
    stop_movement()

def _do_pickup():
    stop_movement()
    d = read_all().get('front')
    if d is not None and d < 20:
        set_conveyor(80)
        time.sleep(2)
        stop_conveyor()

def _handle_client(conn, addr):
    conn.settimeout(1.0)
    with conn:
        try:
            while True:
                try:
                    data = conn.recv(1024)
                except socket.timeout:
                    continue
                if not data:
                    break
                cmd = data.decode().strip().upper()
                dists = read_all()
                front = dists.get('front') or 999
                left_d = dists.get('left') or 999
                right_d = dists.get('right') or 999
                print(f"TCP CMD:{cmd} | F:{front} L:{left_d} R:{right_d}")

                # obstacle avoidance
                try:
                    if front < 15:
                        _do_stop()
                        if left_d > right_d:
                            _do_left(60)
                        else:
                            _do_right(60)
                        time.sleep(0.4)
                        _do_stop()
                        conn.sendall(b'OBSTACLE_AVOIDED\n')
                        continue
                except Exception:
                    pass

                # commands
                if cmd == 'FORWARD':
                    _do_forward(80)
                    conn.sendall(b'OK\n')
                elif cmd == 'LEFT':
                    _do_left(60)
                    conn.sendall(b'OK\n')
                elif cmd == 'RIGHT':
                    _do_right(60)
                    conn.sendall(b'OK\n')
                elif cmd == 'STOP':
                    _do_stop()
                    conn.sendall(b'OK\n')
                elif cmd == 'PICKUP':
                    _do_pickup()
                    conn.sendall(b'OK\n')
                else:
                    _do_stop()
                    conn.sendall(b'UNKNOWN\n')
        except Exception as e:
            print('TCP client error:', e)

def run_tcp_server(host='0.0.0.0', port=9999):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((host, port))
    s.listen(2)
    print(f'TCP control server listening on {host}:{port}')
    try:
        while True:
            conn, addr = s.accept()
            print('TCP connected from', addr)
            t = threading.Thread(target=_handle_client, args=(conn, addr), daemon=True)
            t.start()
    except Exception as e:
        print('TCP server stopped:', e)
    finally:
        try:
            s.close()
        except Exception:
            pass

# --- streaming ---
MJPG_BIN = os.path.join(os.path.dirname(__file__), 'mjpg-streamer', 'mjpg-streamer-experimental', 'mjpg_streamer')

def start_mjpg_subprocess():
    # Check for system-installed binary too
    candidates = [MJPG_BIN, '/usr/local/bin/mjpg_streamer', '/usr/bin/mjpg_streamer']
    for c in candidates:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            cmd = [c, '-i', './input_uvc.so -r 1280x720 -f 30', '-o', './output_http.so -p 8080 -w ./www']
            p = subprocess.Popen(cmd, cwd=os.path.dirname(c) or os.getcwd())
            return p
    return None

# internal MJPEG server if no binary
stream_app = Flask('stream')
_vcap = None

def _stream_generator():
    global _vcap
    if _vcap is None:
        _vcap = cv2.VideoCapture(0)
    while True:
        ret, frame = _vcap.read()
        if not ret:
            time.sleep(0.05)
            continue
        ret, jpg = cv2.imencode('.jpg', frame)
        if not ret:
            continue
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + jpg.tobytes() + b'\r\n')

@stream_app.route('/stream')
def stream():
    return Response(_stream_generator(), mimetype='multipart/x-mixed-replace; boundary=frame')

def run_stream_internal():
    stream_app.run(host='0.0.0.0', port=8080, threaded=True)

# --- API ---
api = Flask('pi_api')

@api.route('/stream')
def stream():
    return Response(_stream_generator(), mimetype='multipart/x-mixed-replace; boundary=frame')

@api.route('/motor/start', methods=['POST'])
def api_motor_start():
    try:
        body = request.get_json() or {}
    except:
        body = {}  # Handle non-JSON requests
    duration = body.get('duration')
    speed = int(body.get('speed', 80))
    print(f"Starting conveyor motors at speed {speed}")
    set_conveyor(speed)
    if duration:
        try:
            d = float(duration)
            threading.Timer(d, stop_conveyor).start()
            print(f"Conveyor will stop after {d} seconds")
        except Exception:
            pass
    return jsonify({'status': 'conveyor started', 'speed': speed, 'duration': duration})

@api.route('/motor/stop', methods=['POST'])
def api_motor_stop():
    print("Stopping conveyor motors")
    stop_conveyor()
    return jsonify({'status': 'conveyor stopped'})

@api.route('/motor/turn', methods=['POST'])
def api_motor_turn():
    body = request.get_json() or {}
    dir_ = body.get('dir')
    speed = int(body.get('speed', 80))
    if dir_ == 'left':
        set_motor('movement_left', -abs(speed))
        set_motor('movement_right', abs(speed))
        return jsonify({'status': 'turning left', 'speed': speed})
    elif dir_ == 'right':
        set_motor('movement_left', abs(speed))
        set_motor('movement_right', -abs(speed))
        return jsonify({'status': 'turning right', 'speed': speed})
    else:
        return jsonify({'error': 'invalid dir'}), 400

@api.route('/motor/move/stop', methods=['POST'])
def api_move_stop():
    stop_movement()
    return jsonify({'status': 'movement stopped'})

@api.route('/sensors', methods=['GET'])
def api_sensors():
    return jsonify(read_all())

@api.route('/emergency', methods=['POST'])
def api_emergency():
    emergency_stop()
    return jsonify({'status': 'EMERGENCY STOP ACTIVATED'})

@api.route('/system/start', methods=['POST'])
def api_system_start():
    # System is already running when daemon starts
    return jsonify({'status': 'Pi system started', 'services': ['motors', 'sensors', 'camera', 'tcp']})

@api.route('/system/stop', methods=['POST'])
def api_system_stop():
    emergency_stop()
    return jsonify({'status': 'Pi system stopped - motors stopped'})

@api.route('/manual/forward', methods=['POST'])
def api_manual_forward():
    set_movement(60)  # Increased speed
    return jsonify({'status': 'moving forward'})

@api.route('/manual/left', methods=['POST'])
def api_manual_left():
    set_motor('movement_left', -50)  # Increased turn speed
    set_motor('movement_right', 50)
    return jsonify({'status': 'turning left'})

@api.route('/manual/right', methods=['POST'])
def api_manual_right():
    set_motor('movement_left', 50)  # Increased turn speed
    set_motor('movement_right', -50)
    return jsonify({'status': 'turning right'})

@api.route('/manual/back', methods=['POST'])
def api_manual_back():
    set_movement(-60)  # Increased reverse speed
    return jsonify({'status': 'moving backward'})

@api.route('/manual/stop', methods=['POST'])
def api_manual_stop():
    stop_movement()
    return jsonify({'status': 'movement stopped'})

@api.route('/health', methods=['GET'])
def api_health():
    return jsonify({'status': 'Pi API running', 'time': datetime.utcnow().isoformat()})

def main():
    # try to start external mjpg_streamer first
    p = start_mjpg_subprocess()
    if p:
        print('Started external mjpg_streamer, PID', p.pid)
    else:
        # launch internal streamer in background thread
        print('Starting internal MJPEG stream on port 8080')
        t = threading.Thread(target=run_stream_internal, daemon=True)
        t.start()

    # start TCP compatibility server in background
    tcp_thread = threading.Thread(target=run_tcp_server, daemon=True)
    tcp_thread.start()

    # start API server (blocking)
    api.run(host='0.0.0.0', port=5000)

if __name__ == '__main__':
    main()
