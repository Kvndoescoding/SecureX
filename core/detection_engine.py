"""SecureX Web — Detection Engine (YOLOv8 + suspicious activity rules)"""

import cv2, time, numpy as np
from dataclasses import dataclass, field
from collections import defaultdict
from datetime import datetime
from ultralytics import YOLO

@dataclass
class Detection:
    class_name: str
    confidence: float
    bbox: tuple
    track_id: int = -1

@dataclass
class Alert:
    camera_name: str
    zone: str
    reason: str
    detections: list
    frame: np.ndarray
    user_email: str = ""
    timestamp: float = field(default_factory=time.time)

    @property
    def time_str(self):
        return datetime.fromtimestamp(self.timestamp).strftime("%H:%M:%S")

    def to_dict(self):
        return {"camera": self.camera_name, "zone": self.zone, "reason": self.reason,
                "time": self.time_str, "user_email": self.user_email,
                "detections": [{"class": d.class_name, "conf": f"{d.confidence:.0%}"} for d in self.detections[:5]]}

COLORS = {"person": (0,220,0), "knife": (0,0,255), "scissors": (0,0,255),
          "baseball bat": (0,128,255), "backpack": (255,165,0), "suitcase": (255,165,0)}

class DetectionEngine:
    def __init__(self, config):
        det = config["detection"]
        sus = config["suspicious_activity"]
        self.model = YOLO(det["model"])
        self.conf = det["confidence_threshold"]
        self.person_conf = det["person_confidence"]
        self.targets = set(det["target_classes"])
        self.loiter_time = sus["loiter_time_sec"]
        self.max_persons = sus["max_persons"]
        self.restricted = sus["restricted_hours"]
        self.cooldown = config["alerts"]["cooldown_sec"]
        self.draw = config["alerts"].get("include_bounding_boxes", True)
        self._trackers = defaultdict(dict)
        self._last_alert = {}
        self._weapons = {"knife", "scissors", "baseball bat"}

    def process(self, frame, cam_name, zone, user_email=""):
        try:
            res = self.model.track(frame, persist=True, conf=self.conf, verbose=False, tracker="bytetrack.yaml")
        except:
            try:
                res = self.model.predict(frame, conf=self.conf, verbose=False)
            except:
                return frame, [], []

        ann = frame.copy()
        dets, alerts = [], []
        persons = 0

        if res and res[0].boxes is not None:
            boxes = res[0].boxes
            for i in range(len(boxes)):
                cls = self.model.names[int(boxes.cls[i])]
                conf = float(boxes.conf[i])
                bbox = tuple(boxes.xyxy[i].cpu().numpy().astype(int))
                if cls not in self.targets:
                    continue
                if cls == "person" and conf < self.person_conf:
                    continue

                tid = int(boxes.id[i]) if boxes.id is not None and i < len(boxes.id) else -1
                d = Detection(cls, conf, bbox, tid)
                dets.append(d)

                if self.draw:
                    c = COLORS.get(cls, (255,255,255))
                    x1,y1,x2,y2 = bbox
                    cv2.rectangle(ann, (x1,y1), (x2,y2), c, 2)
                    lbl = f"{cls} {conf:.0%}" + (f" #{tid}" if tid >= 0 else "")
                    (tw,th),_ = cv2.getTextSize(lbl, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                    cv2.rectangle(ann, (x1,y1-th-8), (x1+tw+4,y1), c, -1)
                    cv2.putText(ann, lbl, (x1+2,y1-4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,0,0), 1)

                if cls == "person":
                    persons += 1
                    if tid >= 0:
                        tr = self._trackers[cam_name]
                        if tid not in tr:
                            tr[tid] = time.time()
                        elif time.time() - tr[tid] >= self.loiter_time:
                            alerts.append(Alert(cam_name, zone,
                                f"LOITERING: Person #{tid} for {time.time()-tr[tid]:.0f}s",
                                dets, ann, user_email))

                if cls in self._weapons:
                    alerts.append(Alert(cam_name, zone, f"WEAPON: {cls} ({conf:.0%})",
                                       dets, ann, user_email))

        if persons > self.max_persons:
            alerts.append(Alert(cam_name, zone, f"CROWD: {persons} people", dets, ann, user_email))
        if persons > 0 and self._night():
            alerts.append(Alert(cam_name, zone, f"NIGHT: {persons} person(s)", dets, ann, user_email))

        # cleanup
        ids = {d.track_id for d in dets if d.class_name == "person" and d.track_id >= 0}
        for tid in [t for t in self._trackers.get(cam_name, {}) if t not in ids]:
            del self._trackers[cam_name][tid]

        # cooldown
        if alerts:
            now = time.time()
            if now - self._last_alert.get(cam_name, 0) < self.cooldown:
                alerts = []
            else:
                self._last_alert[cam_name] = now

        return ann, dets, alerts

    def _night(self):
        rh = self.restricted
        if not rh.get("enabled"):
            return False
        now = datetime.now().time()
        s = datetime.strptime(rh["start"], "%H:%M").time()
        e = datetime.strptime(rh["end"], "%H:%M").time()
        return (now >= s or now <= e) if s > e else (s <= now <= e)
