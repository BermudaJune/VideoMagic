from __future__ import annotations

from typing import Dict, Optional
import uuid

from fastapi import HTTPException

from videomagic.config import Settings
from videomagic.core.security import TokenError, create_access_token, decode_access_token, hash_password
from videomagic.storage import DBStore, User


class AuthService:
    def __init__(self, settings: Settings, db: DBStore):
        self.settings = settings
        self.db = db

    def register_user(self, username: str, password: Optional[str], phone: Optional[str], is_admin: bool = False) -> User:
        if not username or len(username) < 3:
            raise HTTPException(status_code=400, detail="用户名至少3位")
        if self.db.get_user_by_username(username):
            raise HTTPException(status_code=409, detail="用户名已存在")
        if phone and self.db.get_user_by_phone(phone):
            raise HTTPException(status_code=409, detail="手机号已被占用")
        if not password:
            password = uuid.uuid4().hex
        if len(password) < 8:
            password = password + ("0" * (8 - len(password)))
        return self.db.create_user(
            username=username,
            password_hash=hash_password(password),
            phone=phone,
            is_admin=is_admin,
        )

    def issue_by_user(self, user: User) -> Dict[str, str]:
        return self._issue_token(user)

    def verify_token(self, token: str) -> User:
        try:
            payload = decode_access_token(token, self.settings.jwt_secret)
            user_id = int(payload.get("uid", 0))
        except (TokenError, ValueError):
            raise HTTPException(status_code=401, detail="无效或过期的登录状态")

        user = self.db.get_user_by_id(user_id)
        if not user:
            raise HTTPException(status_code=401, detail="用户不存在")
        return user

    def _issue_token(self, user: User) -> Dict[str, str]:
        expire_seconds = max(1, self.settings.jwt_expire_hours) * 3600
        token = create_access_token(
            {
                "uid": user.id,
                "username": user.username,
                "is_admin": bool(user.is_admin),
            },
            self.settings.jwt_secret,
            expire_seconds,
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_in": expire_seconds,
        }


def user_public_dict(user: User) -> Dict[str, object]:
    return {
        "id": user.id,
        "username": user.username,
        "phone": user.phone,
        "is_admin": bool(user.is_admin),
        "coins": float(user.coins),
        "created_at": user.created_at,
    }
