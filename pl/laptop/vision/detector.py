import torch
import os
from ultralytics import YOLO

# Use ultralytics YOLO directly
model = YOLO('yolov5n.pt')

def detect(frame):
    results = model(frame, conf=0.4)
    # Convert to torch tensor format for compatibility
    if len(results) > 0 and len(results[0].boxes) > 0:
        boxes = results[0].boxes
        # Format: x1, y1, x2, y2, conf, class
        detections = torch.cat([
            boxes.xyxy,  # x1, y1, x2, y2
            boxes.conf.unsqueeze(1),  # confidence
            boxes.cls.unsqueeze(1)   # class
        ], dim=1)
        return detections
    else:
        return torch.empty((0, 6))
