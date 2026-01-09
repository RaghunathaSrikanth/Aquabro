from collections import Counter
import time

ROI_Y = 350
TRACK_TTL = 10.0  # seconds before a stale track is removed
tracked = {}

def update_object(track_id, cls, conf, cy):
    now = time.time()
    if track_id not in tracked:
        tracked[track_id] = {
            "classes": [],
            "conf": [],
            "crossed": False,
            "last_seen": now
        }

    t = tracked[track_id]
    t["classes"].append(cls)
    t["conf"].append(conf)
    t["last_seen"] = now

    if not t["crossed"] and cy > ROI_Y:
        t["crossed"] = True
        return finalize(track_id)

    cleanup_stale()

def finalize(track_id):
    data = tracked.pop(track_id, None)
    if not data:
        return None
    final_class = Counter(data["classes"]).most_common(1)[0][0]
    return final_class, max(data["conf"])

def cleanup_stale():
    now = time.time()
    stale = [tid for tid, v in tracked.items() if now - v.get('last_seen', 0) > TRACK_TTL]
    for tid in stale:
        tracked.pop(tid, None)
