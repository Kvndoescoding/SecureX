"""SecureX Web — Event Logger"""
import csv, threading
from datetime import datetime
from pathlib import Path

class EventLogger:
    def __init__(self):
        self.log_dir = Path("./logs")
        self.log_dir.mkdir(exist_ok=True)
        self._lock = threading.Lock()
        self._date = None
        self._path = None
        self._rotate()

    def _rotate(self):
        today = datetime.now().strftime("%Y%m%d")
        if today == self._date:
            return
        self._date = today
        self._path = self.log_dir / f"securex_{today}.csv"
        if not self._path.exists():
            with open(self._path, "w", newline="") as f:
                csv.writer(f).writerow(["timestamp","type","camera","zone","reason","detections","user"])

    def log_alert(self, camera, zone, reason, detections=None, user_email=""):
        det = "; ".join(f"{d.class_name}({d.confidence:.0%})" for d in (detections or [])[:10])
        self._write("ALERT", camera, zone, reason, det, user_email)

    def log_system(self, event, user_email=""):
        self._write("SYSTEM", "-", "-", event, "", user_email)

    def _write(self, etype, camera, zone, reason, dets, user):
        with self._lock:
            self._rotate()
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with open(self._path, "a", newline="") as f:
                csv.writer(f).writerow([ts, etype, camera, zone, reason, dets, user])

    def get_recent(self, limit=50):
        alerts = []
        if self._path and self._path.exists():
            with open(self._path) as f:
                for row in csv.DictReader(f):
                    if row.get("type") == "ALERT":
                        alerts.append(row)
        return alerts[-limit:]
