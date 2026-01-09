import threading
import cv2
import numpy as np

# Shared frame storage
latest_frame = None
frame_lock = threading.Lock()

def update_frame(frame):
    global latest_frame
    with frame_lock:
        latest_frame = frame.copy()

def get_frame():
    global latest_frame
    with frame_lock:
        if latest_frame is not None:
            return latest_frame.copy()
    return None