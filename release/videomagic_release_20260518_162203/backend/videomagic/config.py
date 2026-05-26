from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    api_key: str
    create_task_url: str
    query_task_url_template: str
    model_name: str
    record_ttl_hours: int
    app_root: Path
    uploads_dir: Path
    outputs_dir: Path
    data_dir: Path
    records_file: Path
    public_base_url: str
    db_file: Path
    jwt_secret: str
    jwt_expire_hours: int
    sms_code_expire_minutes: int
    sms_dev_mode: bool
    aliyun_access_key_id: str
    aliyun_access_key_secret: str
    aliyun_sms_sign_name: str
    aliyun_sms_template_code: str
    manual_payment_qr_url: str
    admin_seed_phone: str


def _read_windows_user_env_var(name: str) -> str:
    if not sys.platform.startswith("win"):
        return ""

    try:
        import winreg  # type: ignore

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as key:
            value, _ = winreg.QueryValueEx(key, name)
            return str(value).strip()
    except Exception:
        return ""


def _resolve_api_key() -> str:
    # 1) Standard process env
    value = os.getenv("DASHSCOPE_API_KEY", "").strip()
    if value:
        return value

    # 2) Windows fallback: read key from HKCU\Environment when process env is not inherited
    value = _read_windows_user_env_var("DASHSCOPE_API_KEY")
    if value:
        return value

    return ""


def _resolve_public_base_url() -> str:
    value = os.getenv("PUBLIC_BASE_URL", "").strip()
    if value:
        return value

    value = _read_windows_user_env_var("PUBLIC_BASE_URL")
    if value:
        return value

    return ""


def load_settings() -> Settings:
    app_root = Path(__file__).resolve().parent.parent
    uploads_dir = app_root / "uploads"
    outputs_dir = app_root / "outputs"
    data_dir = app_root / "data"
    records_file = data_dir / "records.json"
    db_file = data_dir / "app.db"

    settings = Settings(
        api_key=_resolve_api_key(),
        create_task_url=os.getenv(
            "DASHSCOPE_CREATE_TASK_URL",
            "https://dashscope.aliyuncs.com/api/v1/services/aigc/image2video/video-synthesis",
        ).strip(),
        query_task_url_template=os.getenv(
            "DASHSCOPE_QUERY_TASK_URL_TEMPLATE",
            "https://dashscope.aliyuncs.com/api/v1/tasks/{task_id}",
        ).strip(),
        model_name="wan2.2-animate-mix",
        record_ttl_hours=24,
        app_root=app_root,
        uploads_dir=uploads_dir,
        outputs_dir=outputs_dir,
        data_dir=data_dir,
        records_file=records_file,
        public_base_url=_resolve_public_base_url(),
        db_file=db_file,
        jwt_secret=os.getenv("JWT_SECRET", "change-me-in-production").strip(),
        jwt_expire_hours=int(os.getenv("JWT_EXPIRE_HOURS", "24")),
        sms_code_expire_minutes=int(os.getenv("SMS_CODE_EXPIRE_MINUTES", "5")),
        sms_dev_mode=os.getenv("SMS_DEV_MODE", "true").strip().lower() in {"1", "true", "yes", "on"},
        aliyun_access_key_id=os.getenv("ALIYUN_ACCESS_KEY_ID", "").strip(),
        aliyun_access_key_secret=os.getenv("ALIYUN_ACCESS_KEY_SECRET", "").strip(),
        aliyun_sms_sign_name=os.getenv("ALIYUN_SMS_SIGN_NAME", "").strip(),
        aliyun_sms_template_code=os.getenv("ALIYUN_SMS_TEMPLATE_CODE", "").strip(),
        manual_payment_qr_url=os.getenv(
            "MANUAL_PAYMENT_QR_URL",
            "https://dummyimage.com/320x320/f8fafc/1e293b.png&text=%E6%89%AB%E7%A0%81%E6%94%AF%E4%BB%98%E5%90%8E%E8%81%94%E7%B3%BB%E7%AE%A1%E7%90%86%E5%91%98",
        ).strip(),
        admin_seed_phone=os.getenv("ADMIN_SEED_PHONE", "13800000001").strip(),
    )

    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.outputs_dir.mkdir(parents=True, exist_ok=True)
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    if not settings.records_file.exists():
        settings.records_file.write_text("[]", encoding="utf-8")

    return settings
