"""
SecureX Web — User Database
Simple JSON file-based user store.
Each user has: email, telegram_username, cameras, created_at.
No passwords — login by email only (magic link style for now, session-based).
"""

import json
import os
import threading
import uuid
from datetime import datetime
from pathlib import Path


DB_PATH = Path(__file__).parent.parent / "data" / "users.json"


class UserDB:
    """Thread-safe JSON user database."""

    def __init__(self):
        self._lock = threading.Lock()
        self._db_path = DB_PATH
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        if not self._db_path.exists():
            self._save({})

    def _load(self) -> dict:
        with open(self._db_path, "r") as f:
            return json.load(f)

    def _save(self, data: dict):
        with open(self._db_path, "w") as f:
            json.dump(data, f, indent=2)

    def create_user(self, email: str, telegram_username: str = "") -> dict:
        """Create a new user. Returns user dict."""
        email = email.strip().lower()
        with self._lock:
            db = self._load()
            if email in db:
                return db[email]

            user = {
                "email": email,
                "user_id": str(uuid.uuid4())[:8],
                "telegram_username": telegram_username.strip().lstrip("@"),
                "telegram_chat_id": "",
                "cameras": [],
                "created_at": datetime.now().isoformat(),
                "last_login": datetime.now().isoformat(),
            }
            db[email] = user
            self._save(db)
            return user

    def get_user(self, email: str) -> dict | None:
        """Get user by email."""
        email = email.strip().lower()
        with self._lock:
            db = self._load()
            user = db.get(email)
            if user:
                user["last_login"] = datetime.now().isoformat()
                db[email] = user
                self._save(db)
            return user

    def update_user(self, email: str, **kwargs) -> dict | None:
        """Update user fields."""
        email = email.strip().lower()
        with self._lock:
            db = self._load()
            if email not in db:
                return None
            for k, v in kwargs.items():
                if k in db[email]:
                    db[email][k] = v
            self._save(db)
            return db[email]

    def set_telegram(self, email: str, username: str, chat_id: str = "") -> dict | None:
        """Update telegram info for a user."""
        email = email.strip().lower()
        with self._lock:
            db = self._load()
            if email not in db:
                return None
            db[email]["telegram_username"] = username.strip().lstrip("@")
            if chat_id:
                db[email]["telegram_chat_id"] = str(chat_id)
            self._save(db)
            return db[email]

    def add_camera(self, email: str, camera: dict) -> dict | None:
        """Add a camera config to user's camera list."""
        email = email.strip().lower()
        with self._lock:
            db = self._load()
            if email not in db:
                return None
            cam_id = f"cam_{len(db[email]['cameras']) + 1}_{str(uuid.uuid4())[:4]}"
            camera["cam_id"] = cam_id
            camera["added_at"] = datetime.now().isoformat()
            db[email]["cameras"].append(camera)
            self._save(db)
            return camera

    def remove_camera(self, email: str, cam_id: str) -> bool:
        """Remove a camera from user's list."""
        email = email.strip().lower()
        with self._lock:
            db = self._load()
            if email not in db:
                return False
            before = len(db[email]["cameras"])
            db[email]["cameras"] = [c for c in db[email]["cameras"] if c.get("cam_id") != cam_id]
            self._save(db)
            return len(db[email]["cameras"]) < before

    def get_cameras(self, email: str) -> list:
        """Get user's camera list."""
        email = email.strip().lower()
        with self._lock:
            db = self._load()
            if email not in db:
                return []
            return db[email].get("cameras", [])

    def get_chat_id_for_user(self, email: str) -> str:
        """Get the telegram chat_id for a user (for sending alerts)."""
        email = email.strip().lower()
        with self._lock:
            db = self._load()
            if email not in db:
                return ""
            return db[email].get("telegram_chat_id", "")

    def get_all_users(self) -> list:
        """Get all users (for admin)."""
        with self._lock:
            db = self._load()
            return list(db.values())

    def user_exists(self, email: str) -> bool:
        email = email.strip().lower()
        with self._lock:
            db = self._load()
            return email in db
