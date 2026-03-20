"""SecureX Web — Telegram Alerter"""
 
import cv2, os, asyncio, threading, subprocess, numpy as np, aiohttp
from pathlib import Path
from datetime import datetime
import json as _json
 
 
class TelegramAlerter:
    API = "https://api.telegram.org/bot{token}"
 
    def __init__(self, config):
        tg = config["telegram"]
        self.bot_token = tg.get("bot_token", "")
        self.chat_id = str(tg.get("chat_id", ""))
        self.base_url = self.API.format(token=self.bot_token)
        self.enabled = config.get("_tg_enabled", False)
 
        alert_cfg = config["alerts"]
        self.snapshot_dir = Path(alert_cfg.get("snapshot_dir", "./snapshots"))
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        self.max_snaps = alert_cfg.get("max_snapshots", 500)
        self.jpeg_q = alert_cfg.get("jpeg_quality", 85)
 
        self._loop = asyncio.new_event_loop()
        threading.Thread(
            target=lambda: (asyncio.set_event_loop(self._loop), self._loop.run_forever()),
            daemon=True
        ).start()
 
        status = "ARMED" if self.enabled else "DISABLED"
        print(f"  Telegram: {status}")
 
    def resolve_chat_id(self, telegram_username):
        """Find chat_id using subprocess to avoid eventlet blocking."""
        if not self.enabled:
            return ""
 
        username = telegram_username.lower().strip().lstrip("@")
        script = (
            "import urllib.request, json\n"
            f"r = urllib.request.urlopen('{self.base_url}/getUpdates', timeout=10)\n"
            "data = json.loads(r.read())\n"
            "for u in data.get('result', []):\n"
            "    m = u.get('message', {})\n"
            f"    if m.get('from', {{}}).get('username','').lower() == '{username}':\n"
            "        print(m.get('chat',{}).get('id',''))\n"
            "        break\n"
        )
 
        try:
            result = subprocess.run(
                ["python", "-c", script],
                capture_output=True, text=True, timeout=15
            )
            chat_id = result.stdout.strip()
            if chat_id:
                print(f"  [OK] Resolved @{username} -> {chat_id}")
                return chat_id
            else:
                print(f"  [WARN] @{username} not found. stderr: {result.stderr[:200]}")
        except Exception as e:
            print(f"  [ERR] Resolve failed: {e}")
 
        return ""
 
    def send_alert(self, chat_id, camera_name, zone, reason, frame, detections=None):
        """Send photo alert to a specific user's chat_id."""
        if not self.enabled or not chat_id:
            return
        snap = self._save(camera_name, frame)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        caption = (
            f"🔴 *SecureX ALERT*\n\n"
            f"📷 *Camera:* {camera_name}\n"
            f"📍 *Zone:* {zone}\n"
            f"⚡ *Trigger:* {reason}\n"
            f"🕐 *Time:* {ts}\n"
        )
        if detections:
            det_s = ", ".join(f"{d.class_name} ({d.confidence:.0%})" for d in detections[:5])
            caption += f"🎯 *Detected:* {det_s}\n"
        asyncio.run_coroutine_threadsafe(
            self._send_photo(str(chat_id), snap, caption), self._loop
        )
 
    async def _send_photo(self, chat_id, photo_path, caption):
        url = f"{self.base_url}/sendPhoto"
        try:
            async with aiohttp.ClientSession() as s:
                with open(photo_path, "rb") as f:
                    data = aiohttp.FormData()
                    data.add_field("chat_id", chat_id)
                    data.add_field("caption", caption)
                    data.add_field("parse_mode", "Markdown")
                    data.add_field("photo", f, filename=Path(photo_path).name)
                    async with s.post(url, data=data, timeout=aiohttp.ClientTimeout(total=30)) as r:
                        if r.status == 200:
                            print(f"  [SENT] Alert -> chat {chat_id}")
                        else:
                            print(f"  [FAIL] Telegram {r.status}")
        except Exception as e:
            print(f"  [FAIL] Telegram: {e}")
 
    def _save(self, cam_name, frame):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        name = cam_name.replace(" ", "_")
        path = self.snapshot_dir / f"{name}_{ts}.jpg"
        cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_q])
        snaps = sorted(self.snapshot_dir.glob("*.jpg"), key=os.path.getmtime)
        while len(snaps) > self.max_snaps:
            try:
                snaps.pop(0).unlink()
            except:
                pass
        return str(path)
 