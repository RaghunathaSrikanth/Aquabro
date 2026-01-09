import cv2
import faulthandler
import time
import requests
import numpy as np
from vision.detector import detect
from vision.tracker import update
from vision.roi_logic import update_object
from database.db import insert_detection
import base64
import threading
from collections import defaultdict, Counter
from shared_frame import update_frame

# configuration
CAP_SOURCE = "http://192.168.0.11:8080/stream"
DASHBOARD_API = "http://192.168.0.3:5000"  # set to dashboard host
PI_API = "http://192.168.0.11:5000"  # Raspberry Pi API base (change if different)

# Class names mapping (COCO dataset classes)
CLASS_NAMES = {
    0: 'person', 1: 'bicycle', 2: 'car', 3: 'motorcycle', 4: 'airplane', 5: 'bus',
    6: 'train', 7: 'truck', 8: 'boat', 9: 'traffic light', 10: 'fire hydrant',
    11: 'stop sign', 12: 'parking meter', 13: 'bench', 14: 'bird', 15: 'cat',
    16: 'dog', 17: 'horse', 18: 'sheep', 19: 'cow', 20: 'elephant', 21: 'bear',
    22: 'zebra', 23: 'giraffe', 24: 'backpack', 25: 'umbrella', 26: 'handbag',
    27: 'tie', 28: 'suitcase', 29: 'frisbee', 30: 'skis', 31: 'snowboard',
    32: 'sports ball', 33: 'kite', 34: 'baseball bat', 35: 'baseball glove',
    36: 'skateboard', 37: 'surfboard', 38: 'tennis racket', 39: 'bottle',
    40: 'wine glass', 41: 'cup', 42: 'fork', 43: 'knife', 44: 'spoon', 45: 'bowl',
    46: 'banana', 47: 'apple', 48: 'sandwich', 49: 'orange', 50: 'broccoli',
    51: 'carrot', 52: 'hot dog', 53: 'pizza', 54: 'donut', 55: 'cake',
    56: 'chair', 57: 'couch', 58: 'potted plant', 59: 'bed', 60: 'dining table',
    61: 'toilet', 62: 'tv', 63: 'laptop', 64: 'mouse', 65: 'remote', 66: 'keyboard',
    67: 'cell phone', 68: 'microwave', 69: 'oven', 70: 'toaster', 71: 'sink',
    72: 'refrigerator', 73: 'book', 74: 'clock', 75: 'vase', 76: 'scissors',
    77: 'teddy bear', 78: 'hair drier', 79: 'toothbrush'
}

# ROI and tracking data
ROI_Y_THRESHOLD = 400  # Objects below this Y coordinate are considered "collected"
track_detections = defaultdict(list)  # Store detections per track ID
finalized_objects = set()  # Track IDs that have been finalized

# Autonomous mode variables
patrol_direction = 1  # 1 for right, -1 for left
patrol_timer = 0
conveyor_stop_timer = 0
conveyor_running = False
last_object_time = 0

def iou(boxA, boxB):
    # boxes: x1,y1,x2,y2
    xA = max(boxA[0], boxB[0])
    yA = max(boxA[1], boxB[1])
    xB = min(boxA[2], boxB[2])
    yB = min(boxA[3], boxB[3])
    interW = max(0, xB - xA)
    interH = max(0, yB - yA)
    interArea = interW * interH
    boxAArea = (boxA[2]-boxA[0])*(boxA[3]-boxA[1])
    boxBArea = (boxB[2]-boxB[0])*(boxB[3]-boxB[1])
    denom = float(boxAArea + boxBArea - interArea)
    if denom == 0:
        return 0.0
    return interArea / denom


def finalize_object_class(track_id, detections_list):
    """Finalize object class based on detection history"""
    if not detections_list:
        return None, 0
    
    # Count occurrences of each class
    class_counts = Counter([d['class'] for d in detections_list])
    
    # Get the most common class
    most_common = class_counts.most_common()
    if len(most_common) == 1:
        final_class = most_common[0][0]
        confidence = max([d['conf'] for d in detections_list if d['class'] == final_class])
    else:
        # If tie, use highest confidence
        max_count = most_common[0][1]
        tied_classes = [cls for cls, count in most_common if count == max_count]
        
        best_detection = max(
            [d for d in detections_list if d['class'] in tied_classes],
            key=lambda x: x['conf']
        )
        final_class = best_detection['class']
        confidence = best_detection['conf']
    
    return final_class, confidence

def post_notify(data):
    try:
        requests.post(f"{DASHBOARD_API}/notify", json=data, timeout=1)
    except Exception:
        pass


def get_mode():
    # cached poll to avoid hammering the dashboard on every frame
    global _cached_mode, _last_mode_check
    now = time.time()
    if now - _last_mode_check < MODE_POLL_INTERVAL:
        return _cached_mode
    _last_mode_check = now
    try:
        r = requests.get(f"{DASHBOARD_API}/mode", timeout=1)
        j = r.json()
        _cached_mode = j.get("state", "manual")
    except Exception:
        # keep last known mode on error
        pass
    return _cached_mode


faulthandler.enable()

# mode polling settings
MODE_POLL_INTERVAL = 1.0
_cached_mode = "manual"
_last_mode_check = 0.0

def open_capture(source):
    cap = cv2.VideoCapture(source)
    if cap.isOpened():
        print(f"Opened capture source: {source}")
        return cap
    print(f"Failed to open capture source: {source}")
    return None


cap = open_capture(CAP_SOURCE)
if cap is None:
    # try numeric webcam index 0 as fallback
    cap = open_capture(0)
    if cap is None:
        print("No camera available. Will retry every 5 seconds...")

while True:
    if cap is None or not getattr(cap, 'isOpened', lambda: False)():
        # try reopening remote stream first
        cap = open_capture(CAP_SOURCE)
        if cap is None:
            cap = open_capture(0)
        if cap is None:
            time.sleep(5)
            continue

    ret, frame = cap.read()
    if not ret or frame is None:
        # connection lost — release and retry
        try:
            cap.release()
        except Exception:
            pass
        cap = None
        time.sleep(0.5)
        continue

    dets = detect(frame)  # tensor Nx6: x1,y1,x2,y2,conf,class
    if dets is None or len(dets) == 0:
        tracked = update(np.empty((0,5)))
    else:
        dets_np = dets.cpu().numpy()
        tracker_input = dets_np[:, :5]  # x1,y1,x2,y2,conf
        tracked = update(tracker_input)

    # Draw detections and tracks on frame
    display_frame = frame.copy()
    
    # Draw ROI line
    cv2.line(display_frame, (0, ROI_Y_THRESHOLD), (display_frame.shape[1], ROI_Y_THRESHOLD), (0, 0, 255), 2)
    cv2.putText(display_frame, 'Collection ROI', (10, ROI_Y_THRESHOLD-10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    
    if dets is not None and len(dets) > 0:
        for det in dets_np:
            x1, y1, x2, y2, conf, cls = det
            class_name = CLASS_NAMES.get(int(cls), f'class_{int(cls)}')
            cv2.rectangle(display_frame, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
            cv2.putText(display_frame, f'{class_name} {conf:.2f}', (int(x1), int(y1)-10), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
    
    for tr in tracked:
        x1, y1, x2, y2, tid = tr
        color = (255, 0, 0) if int(tid) in finalized_objects else (0, 255, 255)
        cv2.rectangle(display_frame, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
        
        # Show detection history for this track
        history = track_detections.get(int(tid), [])
        history_text = f'ID:{int(tid)} ({len(history)} dets)'
        if history:
            class_counts = Counter([d['class'] for d in history])
            most_common = class_counts.most_common(1)[0]
            class_name = CLASS_NAMES.get(int(most_common[0]), f'class_{most_common[0]}')
            history_text += f' {class_name}:{most_common[1]}'
        
        cv2.putText(display_frame, history_text, (int(x1), int(y2)+15), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
    
    # Store frame for dashboard (save to file)
    try:
        cv2.imwrite('c:/pl/latest_detection_frame.jpg', display_frame)
    except Exception:
        pass

    # Show the frame in popup window
    cv2.imshow('Detection & Tracking', display_frame)
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break
    for tr in tracked:
        x1,y1,x2,y2,tid = tr
        track_id = int(tid)
        
        # Check if object crossed ROI
        center_y = (y1 + y2) / 2
        
        box_t = [x1,y1,x2,y2]
        best_iou = 0
        best_idx = None
        if dets is not None and len(dets) > 0:
            for i in range(len(dets_np)):
                dbox = dets_np[i, :4].tolist()
                val = iou(box_t, dbox)
                if val > best_iou:
                    best_iou = val
                    best_idx = i

        # If we have a matching detection, store it
        if best_idx is not None and best_iou > 0.1:
            cls = int(dets_np[best_idx, 5])
            conf = float(dets_np[best_idx, 4])
            
            # Add detection to track history
            track_detections[track_id].append({
                'class': str(cls),
                'conf': conf,
                'y_pos': center_y
            })
        
        # Check if object crossed ROI and should be finalized
        if center_y > ROI_Y_THRESHOLD and track_id not in finalized_objects:
            detections_list = track_detections.get(track_id, [])
            if detections_list:  # Only finalize if we have detections
                final_class, confidence = finalize_object_class(track_id, detections_list)
                if final_class:
                    final_class_name = CLASS_NAMES.get(int(final_class), f'class_{final_class}')
                    finalized_objects.add(track_id)
                    insert_detection(final_class_name, confidence)
                    post_notify({
                        "type": "detection", 
                        "class": final_class_name, 
                        "confidence": round(confidence * 100, 1),
                        "track_id": track_id,
                        "detection_count": len(detections_list)
                    })

    # For each track, find best matching detection by IoU
    mode = get_mode()
    if mode == "autonomous":
        current_time = time.time()
        
        # Autonomous object tracking and collection
        try:
            if len(tracked) > 0:
                last_object_time = current_time
                
                # Start conveyor when objects detected
                if not conveyor_running:
                    requests.post(f"{PI_API}/motor/start", json={"speed": 60}, timeout=0.5)
                    conveyor_running = True
                    conveyor_stop_timer = 0
                
                # Get the closest tracked object
                closest_track = min(tracked, key=lambda t: t[1])  # Sort by y-coordinate (closest to bottom)
                x1, y1, x2, y2, tid = closest_track
                
                # Calculate center of object
                center_x = int((x1 + x2) / 2)
                frame_center = frame.shape[1] // 2
                
                # Auto-tracking: adjust movement to center object (slow speed)
                if abs(center_x - frame_center) > 50:  # Dead zone
                    if center_x < frame_center - 50:
                        # Object is on left, turn left slowly
                        requests.post(f"{PI_API}/manual/left", timeout=0.5)
                    elif center_x > frame_center + 50:
                        # Object is on right, turn right slowly
                        requests.post(f"{PI_API}/manual/right", timeout=0.5)
                else:
                    # Object is centered, move forward slowly
                    requests.post(f"{PI_API}/manual/forward", timeout=0.5)
                    
            else:
                # No objects detected - start patrolling and stop conveyor
                if conveyor_running and current_time - last_object_time > 2.0:  # Stop conveyor after 2 seconds
                    requests.post(f"{PI_API}/motor/stop", timeout=0.5)
                    conveyor_running = False
                
                # Patrolling behavior - slow rotation to search for objects
                if current_time - patrol_timer > 1.0:  # Change direction every 1 second
                    if patrol_direction == 1:
                        requests.post(f"{PI_API}/manual/right", timeout=0.5)  # Turn right slowly
                    else:
                        requests.post(f"{PI_API}/manual/left", timeout=0.5)   # Turn left slowly
                    
                    patrol_timer = current_time
                    # Change patrol direction every 10 seconds
                    if int(current_time) % 10 == 0:
                        patrol_direction *= -1
                        
            # Stop conveyor 5 seconds after object crosses ROI
            if conveyor_running and conveyor_stop_timer > 0 and current_time - conveyor_stop_timer > 5.0:
                requests.post(f"{PI_API}/motor/stop", timeout=0.5)
                conveyor_running = False
                conveyor_stop_timer = 0
                
        except Exception:
            pass
