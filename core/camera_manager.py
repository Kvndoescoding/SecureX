"""
SecureX Web — Camera Manager
Threaded multi-camera capture with dynamic add/remove.
Supports: USB webcams (incl Iriun/DroidCam), RTSP, video files.
"""

import cv2, threading, time, base64
import numpy as np
from typing import Optional


class CameraStream:
    def __init__(self, cam_id, name, source, zone="default", user_email=""):
        self.cam_id = cam_id
        self.name = name
        self.source = source
        self.zone = zone
        self.user_email = user_email
        self._cap = None
        self._frame = None
        self._annotated = None
        self._lock = threading.Lock()
        self._thread = None
        self.alive = False
        self.fps = 0.0
        self.detection_count = 0

    def start(self):
        self._cap = cv2.VideoCapture(self.source)
        if not self._cap.isOpened():
            self.alive = False
            return False
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 2)
        if isinstance(self.source, int):
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self.alive = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def _loop(self):
        count, timer = 0, time.time()
        while self.alive:
            ret, frame = self._cap.read()
            if not ret:
                if isinstance(self.source, str) and not self.source.startswith("rtsp"):
                    self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                self.alive = False
                break
            with self._lock:
                self._frame = frame
            count += 1
            e = time.time() - timer
            if e >= 1.0:
                self.fps = count / e
                count, timer = 0, time.time()
            time.sleep(0.015)

    def read(self):
        with self._lock:
            return self._frame.copy() if self._frame is not None else None

    def set_annotated(self, frame):
        with self._lock:
            self._annotated = frame

    def get_jpeg(self, quality=70):
        with self._lock:
            f = self._annotated if self._annotated is not None else self._frame
        if f is None:
            return None
        _, buf = cv2.imencode('.jpg', f, [cv2.IMWRITE_JPEG_QUALITY, quality])
        return buf.tobytes()

    def get_base64(self, quality=55):
        j = self.get_jpeg(quality)
        return base64.b64encode(j).decode() if j else None

    def stop(self):
        self.alive = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)
        if self._cap:
            self._cap.release()


class CameraManager:
    def __init__(self):
        self.streams = {}
        self._counter = 0
        self._lock = threading.Lock()

    def add_camera(self, name, source, zone="default", user_email=""):
        with self._lock:
            self._counter += 1
            cam_id = f"cam_{self._counter}"
            try:
                source = int(source)
            except (ValueError, TypeError):
                pass
            s = CameraStream(cam_id, name, source, zone, user_email)
            ok = s.start()
            if ok:
                self.streams[cam_id] = s
            return {"cam_id": cam_id, "name": name, "source": str(source),
                    "zone": zone, "alive": ok, "user_email": user_email}

    def remove_camera(self, cam_id):
        with self._lock:
            s = self.streams.pop(cam_id, None)
            if s:
                s.stop()
                return True
            return False

    def stop_all(self):
        with self._lock:
            for s in self.streams.values():
                s.stop()
            self.streams.clear()

    def get_user_streams(self, email):
        return [s for s in self.streams.values() if s.user_email == email]

    def get_stream(self, cam_id):
        return self.streams.get(cam_id)

    def get_all(self):
        return list(self.streams.values())

    def get_status(self, email=None):
        streams = self.get_user_streams(email) if email else self.get_all()
        return [{"cam_id": s.cam_id, "name": s.name, "source": str(s.source),
                 "zone": s.zone, "alive": s.alive, "fps": round(s.fps, 1),
                 "detections": s.detection_count} for s in streams]
