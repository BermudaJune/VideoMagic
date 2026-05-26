from __future__ import annotations

import random
import re
from typing import Dict, Optional

from fastapi import HTTPException

from videomagic.config import Settings
from videomagic.storage import DBStore

PHONE_RE = re.compile(r"^1\d{10}$")


class SMSService:
    def __init__(self, settings: Settings, db: DBStore):
        self.settings = settings
        self.db = db

    def send_code(self, phone: str) -> Dict[str, object]:
        if not PHONE_RE.match(phone):
            raise HTTPException(status_code=400, detail="手机号格式不正确")

        code = f"{random.randint(0, 999999):06d}"
        self.db.save_sms_code(phone=phone, code=code, expire_minutes=self.settings.sms_code_expire_minutes)

        # Local-first implementation: keep development smooth even when cloud SMS credentials are incomplete.
        message = "验证码已发送"
        provider = "mock"
        debug_code: Optional[str] = None

        aliyun_ready = bool(
            self.settings.aliyun_access_key_id
            and self.settings.aliyun_access_key_secret
            and self.settings.aliyun_sms_sign_name
            and self.settings.aliyun_sms_template_code
        )
        if aliyun_ready and not self.settings.sms_dev_mode:
            # Production hook point: integrate official Alibaba Cloud SMS SDK here.
            provider = "aliyun_pending_sdk"
            message = "验证码已记录（待接入阿里云短信SDK发送）"
        else:
            debug_code = code

        return {
            "ok": True,
            "message": message,
            "provider": provider,
            "expire_minutes": self.settings.sms_code_expire_minutes,
            "debug_code": debug_code,
        }

    def verify_code(self, phone: str, code: str) -> bool:
        return self.db.consume_sms_code(phone=phone, code=code)
