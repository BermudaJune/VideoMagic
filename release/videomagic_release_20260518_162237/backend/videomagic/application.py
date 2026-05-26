from __future__ import annotations

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.v1.qa import router as qa_router
from videomagic.config import load_settings
from videomagic.routers import router
from videomagic.core.security import hash_password
from videomagic.services import AuthService, DashScopeClient, SMSService
from videomagic.storage import DBStore, RecordStore


def create_app() -> FastAPI:
    settings = load_settings()
    db = DBStore(settings.db_file)
    db.init()

    app = FastAPI(title="Wan Video Face Replace Demo")
    app.state.settings = settings
    app.state.db = db
    app.state.store = RecordStore(settings)
    app.state.client = DashScopeClient(settings)
    app.state.auth = AuthService(settings, db)
    app.state.sms = SMSService(settings, db)

    # Bootstrap default admin for local development (SMS login by phone).
    admin_name = "Bermuda"
    admin_pwd = "1234567890"
    admin_user = db.ensure_user(admin_name, hash_password(admin_pwd), phone=None, is_admin=True)
    if settings.admin_seed_phone:
        try:
            if not admin_user.phone:
                db.update_user_phone(admin_user.id, settings.admin_seed_phone)
        except Exception:
            pass

    app.mount("/uploads", StaticFiles(directory=str(settings.uploads_dir)), name="uploads")
    app.mount("/outputs", StaticFiles(directory=str(settings.outputs_dir)), name="outputs")

    app.include_router(router)
    app.include_router(qa_router)
    return app
