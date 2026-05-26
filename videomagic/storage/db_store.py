from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

UTC = timezone.utc


def now_utc() -> datetime:
    return datetime.now(UTC)


def now_iso() -> str:
    return now_utc().isoformat(timespec="seconds")


@dataclass
class User:
    id: int
    username: str
    password_hash: str
    phone: Optional[str]
    is_admin: bool
    coins: float
    created_at: str


class DBStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _table_columns(self, conn: sqlite3.Connection, table: str) -> List[str]:
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
        return [str(r[1]) for r in rows]

    def init(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    phone TEXT UNIQUE,
                    is_admin INTEGER NOT NULL DEFAULT 0,
                    coins REAL NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sms_codes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    phone TEXT NOT NULL,
                    code TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    used INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS usage_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    task_id TEXT,
                    mode TEXT,
                    duration_seconds REAL NOT NULL,
                    coins_cost REAL NOT NULL,
                    note TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS admin_coin_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_user_id INTEGER NOT NULL,
                    target_user_id INTEGER NOT NULL,
                    delta_coins REAL NOT NULL,
                    note TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (admin_user_id) REFERENCES users(id),
                    FOREIGN KEY (target_user_id) REFERENCES users(id)
                );
                """
            )

            # Lightweight migration from older schema (balance_normal / balance_pro).
            cols = set(self._table_columns(conn, "users"))
            if "coins" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN coins REAL NOT NULL DEFAULT 0")
                cols = set(self._table_columns(conn, "users"))
            if "balance_normal" in cols or "balance_pro" in cols:
                conn.execute(
                    """
                    UPDATE users
                    SET coins = COALESCE(balance_normal, 0) + COALESCE(balance_pro, 0)
                    WHERE coins = 0
                    """
                )

    def _row_to_user(self, row: sqlite3.Row) -> User:
        return User(
            id=int(row["id"]),
            username=str(row["username"]),
            password_hash=str(row["password_hash"]),
            phone=(str(row["phone"]) if row["phone"] is not None else None),
            is_admin=bool(row["is_admin"]),
            coins=float(row["coins"]),
            created_at=str(row["created_at"]),
        )

    def create_user(self, username: str, password_hash: str, phone: Optional[str], is_admin: bool = False) -> User:
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO users (username, password_hash, phone, is_admin, coins, created_at)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (username, password_hash, phone, int(is_admin), now_iso()),
            )
            user_id = int(cur.lastrowid)
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                raise RuntimeError("failed to create user")
            return self._row_to_user(row)

    def get_user_by_username(self, username: str) -> Optional[User]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
            return self._row_to_user(row) if row else None

    def get_user_by_phone(self, phone: str) -> Optional[User]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
            return self._row_to_user(row) if row else None

    def get_user_by_id(self, user_id: int) -> Optional[User]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return self._row_to_user(row) if row else None

    def list_users(self, limit: int = 200) -> List[User]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM users ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
            return [self._row_to_user(row) for row in rows]

    def ensure_user(self, username: str, password_hash: str, phone: Optional[str], is_admin: bool) -> User:
        existing = self.get_user_by_username(username)
        if existing:
            return existing
        return self.create_user(username=username, password_hash=password_hash, phone=phone, is_admin=is_admin)

    def update_user_phone(self, user_id: int, phone: str) -> User:
        with self._conn() as conn:
            conn.execute("UPDATE users SET phone = ? WHERE id = ?", (phone, user_id))
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                raise ValueError("user not found")
            return self._row_to_user(row)

    def change_coins(self, user_id: int, delta: float) -> User:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                raise ValueError("user not found")

            new_value = float(row["coins"]) + float(delta)
            if new_value < -1e-9:
                raise ValueError("insufficient balance")
            conn.execute("UPDATE users SET coins = ? WHERE id = ?", (new_value, user_id))

            updated = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if updated is None:
                raise RuntimeError("user vanished after balance update")
            return self._row_to_user(updated)

    def set_coins(self, user_id: int, value: float) -> User:
        if value < 0:
            raise ValueError("coins must be >= 0")
        with self._conn() as conn:
            conn.execute("UPDATE users SET coins = ? WHERE id = ?", (float(value), user_id))
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                raise ValueError("user not found")
            return self._row_to_user(row)

    def add_admin_coin_log(self, admin_user_id: int, target_user_id: int, delta_coins: float, note: str = "") -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO admin_coin_logs (admin_user_id, target_user_id, delta_coins, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (int(admin_user_id), int(target_user_id), float(delta_coins), note, now_iso()),
            )

    def list_admin_coin_logs(self, limit: int = 200) -> List[Dict[str, object]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM admin_coin_logs ORDER BY created_at DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
            return [dict(row) for row in rows]

    def add_usage_log(self, user_id: int, task_id: str, mode: str, duration_seconds: float, coins_cost: float, note: str = "") -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO usage_logs (user_id, task_id, mode, duration_seconds, coins_cost, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, task_id, mode, float(duration_seconds), float(coins_cost), note, now_iso()),
            )

    def list_usage_logs_by_user(self, user_id: int, limit: int = 100) -> List[Dict[str, object]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM usage_logs WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, int(limit)),
            ).fetchall()
            return [dict(row) for row in rows]

    def save_sms_code(self, phone: str, code: str, expire_minutes: int) -> None:
        expires_at = (now_utc() + timedelta(minutes=expire_minutes)).isoformat(timespec="seconds")
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO sms_codes (phone, code, expires_at, used, created_at) VALUES (?, ?, ?, 0, ?)",
                (phone, code, expires_at, now_iso()),
            )

    def consume_sms_code(self, phone: str, code: str) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT * FROM sms_codes
                WHERE phone = ? AND code = ? AND used = 0
                ORDER BY id DESC LIMIT 1
                """,
                (phone, code),
            ).fetchone()
            if row is None:
                return False

            expires_at = datetime.fromisoformat(str(row["expires_at"]))
            if expires_at < now_utc():
                return False

            conn.execute("UPDATE sms_codes SET used = 1 WHERE id = ?", (int(row["id"]),))
            return True

    def cleanup_sms_codes(self) -> int:
        with self._conn() as conn:
            cutoff = now_utc().isoformat(timespec="seconds")
            cur = conn.execute("DELETE FROM sms_codes WHERE expires_at < ? OR used = 1", (cutoff,))
            return int(cur.rowcount)
