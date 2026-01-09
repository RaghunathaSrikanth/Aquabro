import numpy as np
import math
import time


class SimpleTracker:
    def __init__(self, max_age=20, max_distance=100):
        self.next_id = 1
        self.tracks = {}  # id -> {bbox, centroid, last_seen, age, hits}
        self.max_age = max_age
        self.max_distance = max_distance

    def _centroid(self, bbox):
        x1, y1, x2, y2 = bbox
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

    def update(self, detections):
        # detections: Nx5 array x1,y1,x2,y2,score
        dets = np.array(detections)
        now = time.time()
        assigned_tracks = set()
        outputs = []

        if dets.size == 0:
            # age existing tracks and remove old ones
            to_del = []
            for tid, t in list(self.tracks.items()):
                t['age'] += 1
                if t['age'] > self.max_age:
                    to_del.append(tid)
            for tid in to_del:
                self.tracks.pop(tid, None)
            return np.array([])

        det_bboxes = dets[:, :4].tolist()
        det_centroids = [self._centroid(b) for b in det_bboxes]

        # build distance matrix between tracks and detections
        track_ids = list(self.tracks.keys())
        if len(track_ids) > 0:
            track_centroids = [self.tracks[tid]['centroid'] for tid in track_ids]
            dist_mat = [[math.hypot(tc[0]-dc[0], tc[1]-dc[1]) for dc in det_centroids] for tc in track_centroids]
        else:
            dist_mat = []

        matched_det = set()
        # greedy matching: for each track find nearest detection
        for i, tid in enumerate(track_ids):
            if len(dist_mat) == 0:
                break
            dists = dist_mat[i]
            min_idx = int(np.argmin(dists))
            if dists[min_idx] < self.max_distance:
                # assign
                bbox = det_bboxes[min_idx]
                self.tracks[tid]['bbox'] = bbox
                self.tracks[tid]['centroid'] = det_centroids[min_idx]
                self.tracks[tid]['last_seen'] = now
                self.tracks[tid]['age'] = 0
                self.tracks[tid]['hits'] += 1
                assigned_tracks.add(tid)
                matched_det.add(min_idx)

        # create new tracks for unmatched detections
        for i, bbox in enumerate(det_bboxes):
            if i in matched_det:
                continue
            tid = self.next_id
            self.next_id += 1
            self.tracks[tid] = {
                'bbox': bbox,
                'centroid': det_centroids[i],
                'last_seen': now,
                'age': 0,
                'hits': 1
            }
            assigned_tracks.add(tid)

        # age and remove old tracks
        to_del = []
        for tid, t in list(self.tracks.items()):
            if tid not in assigned_tracks:
                t['age'] += 1
            if t['age'] > self.max_age:
                to_del.append(tid)
        for tid in to_del:
            self.tracks.pop(tid, None)

        # prepare output: list all currently active tracks
        for tid, t in self.tracks.items():
            x1, y1, x2, y2 = t['bbox']
            outputs.append([x1, y1, x2, y2, tid])

        return np.array(outputs)


tracker = SimpleTracker(max_age=20, max_distance=120)


def update(detections):
    return tracker.update(detections)
