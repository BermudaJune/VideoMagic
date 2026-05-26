from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

from videomagic.storage import DBStore, RecordStore

KB_INDEX_FILE = Path("data") / "knowledge_index.json"


def _tokenize(text: str) -> List[str]:
    text = text.lower()
    text = re.sub(r"[^\w\u4e00-\u9fff]+", " ", text)
    raw = [t for t in text.split() if t]
    out: List[str] = []
    for t in raw:
        if re.fullmatch(r"[a-z0-9_]+", t):
            if len(t) >= 2:
                out.append(t)
            continue
        # Keep Chinese strings and also split into chars to improve recall without external tokenizer.
        if re.search(r"[\u4e00-\u9fff]", t):
            out.append(t)
            out.extend([ch for ch in t if re.fullmatch(r"[\u4e00-\u9fff]", ch)])
    return out


def _load_index(index_file: Path = KB_INDEX_FILE) -> List[Dict[str, Any]]:
    if not index_file.exists():
        return []
    try:
        raw = index_file.read_text(encoding="utf-8")
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def search_knowledge_base(query: str) -> List[Dict[str, str]]:
    """
    Tool 1: 在本地知识库中检索相关内容。

    Returns top 3 snippets:
    [{"file": "...", "snippet": "..."}, ...]
    """
    items = _load_index()
    if not items:
        return []

    q_tokens = set(_tokenize(query))
    if not q_tokens:
        return []

    scored: List[Dict[str, Any]] = []
    for it in items:
        content = str(it.get("content", ""))
        c_tokens = set(_tokenize(content))
        overlap = len(q_tokens & c_tokens)
        if overlap <= 0:
            continue
        scored.append(
            {
                "file": str(it.get("file", "unknown")),
                "snippet": content[:320],
                "score": overlap,
            }
        )

    scored.sort(key=lambda x: x["score"], reverse=True)
    top = scored[:3]
    return [{"file": x["file"], "snippet": x["snippet"]} for x in top]


def get_user_info(user_id: int, db: DBStore, store: RecordStore) -> Dict[str, Any]:
    """
    Tool 2: 获取用户余额 + 当前任务数量 + 最近一条任务状态。
    """
    user = db.get_user_by_id(int(user_id))
    if not user:
        return {"found": False, "user_id": user_id}

    records = store.list_recent(owner_user_id=user.id, is_admin=False)
    active_count = 0
    last_status = "无任务"
    if records:
        last_status = str(records[0].get("status", "UNKNOWN"))
        active_count = sum(1 for r in records if str(r.get("status", "")) in {"PENDING", "RUNNING"})

    return {
        "found": True,
        "user_id": user.id,
        "balance": float(user.coins),
        "active_task_count": int(active_count),
        "latest_task_status": last_status,
    }
