from __future__ import annotations

import json
from datetime import datetime, timedelta
from threading import RLock
from typing import Any, Dict, List, Optional

from videomagic.config import Settings


class RecordStore:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._lock = RLock()

    @staticmethod
    def _utc_now() -> datetime:
        return datetime.utcnow()

    @classmethod
    def _now_str(cls) -> str:
        return cls._utc_now().isoformat(timespec="seconds") + "Z"

    @staticmethod
    def _parse_iso_utc(value: str) -> Optional[datetime]:
        try:
            text = value[:-1] if value.endswith("Z") else value
            return datetime.fromisoformat(text)
        except Exception:
            return None

    def _read_all(self) -> List[Dict[str, Any]]:
        try:
            raw = self.settings.records_file.read_text(encoding="utf-8")
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _write_all(self, records: List[Dict[str, Any]]) -> None:
        self.settings.records_file.write_text(
            json.dumps(records, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _prune(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        cutoff = self._utc_now() - timedelta(hours=self.settings.record_ttl_hours)
        kept: List[Dict[str, Any]] = []
        for record in records:
            created_at = str(record.get("created_at", ""))
            parsed = self._parse_iso_utc(created_at)
            if parsed and parsed >= cutoff:
                kept.append(record)
        return kept

    def _list_recent_unlocked(self) -> List[Dict[str, Any]]:
        records = self._read_all()
        pruned = self._prune(records)
        if len(pruned) != len(records):
            self._write_all(pruned)
        return pruned

    def list_recent(self, owner_user_id: Optional[int] = None, is_admin: bool = False) -> List[Dict[str, Any]]:
        with self._lock:
            records = self._list_recent_unlocked()
            if is_admin:
                return records
            if owner_user_id is None:
                return []
            return [r for r in records if int(r.get("owner_user_id", -1)) == int(owner_user_id)]

    def add(self, record: Dict[str, Any]) -> None:
        with self._lock:
            records = self._list_recent_unlocked()
            records.insert(0, record)
            self._write_all(records)

    def get_by_id(self, record_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            for record in self._list_recent_unlocked():
                if record.get("id") == record_id:
                    return record
            return None

    def get_by_task_id(self, task_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            for record in self._list_recent_unlocked():
                if record.get("task_id") == task_id:
                    return record
            return None

    def update(self, record_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            records = self._list_recent_unlocked()
            found: Optional[Dict[str, Any]] = None
            for record in records:
                if record.get("id") == record_id:
                    record.update(updates)
                    found = record
                    break
            if found:
                self._write_all(records)
            return found

    def update_by_task_id(self, task_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            records = self._list_recent_unlocked()
            found: Optional[Dict[str, Any]] = None
            for record in records:
                if record.get("task_id") == task_id:
                    record.update(updates)
                    found = record
                    break
            if found:
                self._write_all(records)
            return found

    def now_str(self) -> str:
        return self._now_str()
