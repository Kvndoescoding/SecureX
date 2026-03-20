"""SecureX Web — Config Loader"""
import os, yaml
from pathlib import Path

DEFAULT_CONFIG = Path(__file__).parent.parent / "configs" / "config.yaml"

def load_config(path=None):
    p = Path(path) if path else DEFAULT_CONFIG
    with open(p) as f:
        c = yaml.safe_load(f) or {}

    # defaults
    c.setdefault("telegram", {"bot_token": ""})
    det = c.setdefault("detection", {})
    det.setdefault("model", "yolov8n.pt")
    det.setdefault("confidence_threshold", 0.40)
    det.setdefault("person_confidence", 0.50)
    det.setdefault("target_classes", ["person"])

    sus = c.setdefault("suspicious_activity", {})
    sus.setdefault("loiter_time_sec", 15)
    sus.setdefault("max_persons", 3)
    sus.setdefault("restricted_hours", {"enabled": False, "start": "23:00", "end": "05:00"})

    al = c.setdefault("alerts", {})
    al.setdefault("cooldown_sec", 60)
    al.setdefault("snapshot_dir", "./snapshots")
    al.setdefault("include_bounding_boxes", True)
    al.setdefault("max_snapshots", 500)
    al.setdefault("jpeg_quality", 85)

    srv = c.setdefault("server", {})
    srv.setdefault("host", "0.0.0.0")
    srv.setdefault("port", 5000)
    srv.setdefault("secret_key", "securex-dev")

    # check telegram
    token = c["telegram"].get("bot_token", "")
    c["_tg_enabled"] = bool(token and not token.startswith("YOUR_"))

    os.makedirs(al["snapshot_dir"], exist_ok=True)
    os.makedirs("./logs", exist_ok=True)
    return c
