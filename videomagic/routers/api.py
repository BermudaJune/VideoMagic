from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from videomagic.services import AuthService, SMSService, user_public_dict
from videomagic.services.dashscope_client import DashScopeClient
from videomagic.storage import DBStore, RecordStore, User
from videomagic.utils import (
    build_public_file_url,
    is_http_url,
    is_probably_public_url,
    parse_mp4_duration_seconds,
    safe_suffix,
)

router = APIRouter()

ALLOWED_IMAGE_EXT = {".jpg", ".jpeg", ".png"}
ALLOWED_VIDEO_EXT = {".mp4"}


def _state(request: Request) -> tuple:
    settings = request.app.state.settings
    db: DBStore = request.app.state.db
    store: RecordStore = request.app.state.store
    client: DashScopeClient = request.app.state.client
    auth: AuthService = request.app.state.auth
    sms: SMSService = request.app.state.sms
    return settings, db, store, client, auth, sms


def _current_user(request: Request, authorization: Optional[str]) -> User:
    _, _, _, _, auth, _ = _state(request)
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="璇峰厛鐧诲綍")
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="璇峰厛鐧诲綍")
    return auth.verify_token(token)


def _require_admin(user: User) -> None:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="管理员权限不足")


def _resolve_uploaded_local_path(request: Request, file_url: str) -> Optional[Path]:
    settings, _, _, _, _, _ = _state(request)
    parsed = urlparse(file_url)
    if parsed.scheme not in {"http", "https"}:
        return None
    path = parsed.path or ""
    if not path.startswith("/uploads/"):
        return None
    name = Path(path).name
    if not name:
        return None
    candidate = settings.uploads_dir / name
    return candidate if candidate.exists() else None


async def _ensure_record_saved_video(
    settings,
    store: RecordStore,
    client: DashScopeClient,
    record_id: str,
    record: dict,
) -> tuple[Path, dict]:
    local_file = str(record.get("local_file") or "").strip()
    if record.get("local_saved") and local_file:
        local_path = settings.outputs_dir / local_file
        if local_path.exists():
            return local_path, record

    video_url = record.get("result_video_url")
    if not video_url:
        raise HTTPException(status_code=400, detail="褰撳墠璁板綍灏氭棤鍙繚瀛樼殑瑙嗛 URL")

    task_id = record.get("task_id", "task")
    filename = f"{task_id}_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}.mp4"
    save_path: Path = settings.outputs_dir / filename

    content = await client.download_video(video_url)
    save_path.write_bytes(content)

    updated = store.update(
        record_id,
        {"local_saved": True, "local_file": save_path.name, "saved_at": store.now_str()},
    )
    return save_path, updated


@router.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    try:
        html = Path("shouye.html").read_text(encoding="utf-8")
        return HTMLResponse(content=html)
    except Exception:
        return HTMLResponse(content=INDEX_HTML)


@router.get("/console", response_class=HTMLResponse)
async def console() -> HTMLResponse:
    return HTMLResponse(content=INDEX_HTML)


@router.post("/api/auth/sms/send")
async def sms_send(request: Request, phone: str = Form(...)):
    _, _, _, _, _, sms = _state(request)
    return sms.send_code(phone.strip())


@router.post("/api/auth/sms/login")
async def sms_login(
    request: Request,
    phone: str = Form(...),
    code: str = Form(...),
    username_if_new: str = Form(""),
):
    _, db, _, _, auth, sms = _state(request)
    phone = phone.strip()
    if not sms.verify_code(phone, code.strip()):
        raise HTTPException(status_code=400, detail="验证码错误或已过期")

    user = db.get_user_by_phone(phone)
    if not user:
        username = username_if_new.strip() or f"u{phone[-4:]}"
        base = username
        idx = 1
        while db.get_user_by_username(username):
            idx += 1
            username = f"{base}_{idx}"
        user = auth.register_user(username=username, password=None, phone=phone, is_admin=False)

    token_data = auth.issue_by_user(user)
    return {"ok": True, "user": user_public_dict(user), **token_data}


@router.get("/api/users/me")
async def users_me(request: Request, authorization: Optional[str] = Header(default=None)):
    user = _current_user(request, authorization)
    return {"ok": True, "user": user_public_dict(user)}


@router.get("/api/users/usage")
async def users_usage(request: Request, authorization: Optional[str] = Header(default=None)):
    _, db, _, _, _, _ = _state(request)
    user = _current_user(request, authorization)
    return {"ok": True, "usage": db.list_usage_logs_by_user(user.id)}


@router.get("/api/payment/info")
async def payment_info(request: Request):
    settings, _, _, _, _, _ = _state(request)
    return {
        "ok": True,
        "qr_image_url": settings.manual_payment_qr_url,
        "message": "请扫码后联系管理员，后台手工加欧布。",
    }


@router.get("/api/admin/users")
async def admin_users(request: Request, authorization: Optional[str] = Header(default=None)):
    _, db, _, _, _, _ = _state(request)
    admin = _current_user(request, authorization)
    _require_admin(admin)
    users = [user_public_dict(u) for u in db.list_users(limit=500)]
    return {"ok": True, "users": users}


@router.post("/api/admin/users/{user_id}/coins")
async def admin_update_user_coins(
    request: Request,
    user_id: int,
    delta_coins: float = Form(0.0),
    set_coins: Optional[float] = Form(default=None),
    note: str = Form(""),
    authorization: Optional[str] = Header(default=None),
):
    _, db, _, _, _, _ = _state(request)
    admin = _current_user(request, authorization)
    _require_admin(admin)

    target = db.get_user_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")

    if set_coins is not None:
        before = target.coins
        updated = db.set_coins(user_id, float(set_coins))
        delta = updated.coins - before
    else:
        if abs(delta_coins) < 1e-9:
            raise HTTPException(status_code=400, detail="delta_coins 涓嶈兘涓?")
        updated = db.change_coins(user_id, float(delta_coins))
        delta = float(delta_coins)

    db.add_admin_coin_log(
        admin_user_id=admin.id,
        target_user_id=user_id,
        delta_coins=delta,
        note=(note.strip() or "manual_adjust"),
    )
    return {"ok": True, "user": user_public_dict(updated), "delta": delta}


@router.get("/api/admin/coin-logs")
async def admin_coin_logs(request: Request, authorization: Optional[str] = Header(default=None)):
    _, db, _, _, _, _ = _state(request)
    admin = _current_user(request, authorization)
    _require_admin(admin)
    return {"ok": True, "logs": db.list_admin_coin_logs(limit=200)}


@router.post("/api/upload/image")
async def upload_image(request: Request, file: UploadFile = File(...), authorization: Optional[str] = Header(default=None)):
    settings, _, _, _, _, _ = _state(request)
    _current_user(request, authorization)
    ext = safe_suffix(file.filename or "")
    if ext not in ALLOWED_IMAGE_EXT:
        raise HTTPException(status_code=400, detail="浜虹墿鍥剧墖浠呮敮鎸?jpg/jpeg/png")

    save_name = f"{uuid.uuid4()}{ext}"
    save_path = settings.uploads_dir / save_name
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="涓婁紶鏂囦欢涓虹┖")
    save_path.write_bytes(content)
    file_url = build_public_file_url(request, f"/uploads/{save_name}", settings.public_base_url)
    return {"ok": True, "file_url": file_url, "file_name": file.filename, "saved_as": save_name}


@router.post("/api/upload/video")
async def upload_video(request: Request, file: UploadFile = File(...), authorization: Optional[str] = Header(default=None)):
    settings, _, _, _, _, _ = _state(request)
    _current_user(request, authorization)
    ext = safe_suffix(file.filename or "")
    if ext not in ALLOWED_VIDEO_EXT:
        raise HTTPException(status_code=400, detail="鍙傝€冭棰戜粎鏀寔 mp4")

    save_name = f"{uuid.uuid4()}{ext}"
    save_path = settings.uploads_dir / save_name
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="涓婁紶鏂囦欢涓虹┖")
    save_path.write_bytes(content)
    file_url = build_public_file_url(request, f"/uploads/{save_name}", settings.public_base_url)

    try:
        duration = parse_mp4_duration_seconds(save_path)
    except Exception:
        duration = None

    return {"ok": True, "file_url": file_url, "file_name": file.filename, "saved_as": save_name, "duration_seconds": duration}


@router.post("/api/start")
async def start_replace(
    request: Request,
    image_url: str = Form(...),
    video_url: str = Form(...),
    mode: str = Form("wan-std"),
    watermark: bool = Form(True),
    authorization: Optional[str] = Header(default=None),
):
    settings, db, store, client, _, _ = _state(request)
    user = _current_user(request, authorization)

    if mode not in {"wan-std", "wan-pro"}:
        raise HTTPException(status_code=400, detail="mode 浠呮敮鎸?wan-std 鎴?wan-pro")
    if not is_http_url(image_url) or not is_http_url(video_url):
        raise HTTPException(status_code=400, detail="image_url/video_url 蹇呴』鏄叕缃?HTTP/HTTPS URL")
    if not is_probably_public_url(image_url) or not is_probably_public_url(video_url):
        detail = {
            "message": "上传资源 URL 不是公网可访问地址，DashScope 无法下载。",
            "image_url": image_url,
            "video_url": video_url,
            "public_base_url": settings.public_base_url or "(鏈厤缃?",
        }
        raise HTTPException(status_code=400, detail=detail)

    local_video = _resolve_uploaded_local_path(request, video_url)
    if not local_video:
        raise HTTPException(status_code=400, detail="褰撳墠鍙敮鎸侀€氳繃鏈郴缁熶笂浼犵殑瑙嗛鍙戣捣浠诲姟")

    try:
        duration_seconds = parse_mp4_duration_seconds(local_video)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"鏃犳硶瑙ｆ瀽瑙嗛鏃堕暱: {exc}")

    if duration_seconds <= 0:
        raise HTTPException(status_code=400, detail="瑙嗛鏃堕暱寮傚父")

    cost_coins = duration_seconds if mode == "wan-std" else duration_seconds * 1.5
    cost_coins = round(float(cost_coins), 3)

    if user.coins + 1e-9 < cost_coins:
        if mode == "wan-std":
            reason = f"余额不足：视频{duration_seconds:.2f}s > 欧布{user.coins:.2f}"
        else:
            reason = f"余额不足：视频{duration_seconds:.2f}s * 1.5 = {cost_coins:.2f} > 欧布{user.coins:.2f}"
        raise HTTPException(status_code=400, detail=reason)

    try:
        db.change_coins(user.id, -cost_coins)
    except ValueError:
        raise HTTPException(status_code=400, detail="余额不足，扣费失败")

    try:
        data = await client.create_task(image_url=image_url, video_url=video_url, mode=mode, watermark=watermark)
    except HTTPException:
        try:
            db.change_coins(user.id, cost_coins)
        except Exception:
            pass
        raise

    output = data.get("output", {})
    task_id = output.get("task_id")
    task_status = output.get("task_status", "UNKNOWN")
    if not task_id:
        db.change_coins(user.id, cost_coins)
        raise HTTPException(status_code=500, detail={"message": "鏈嬁鍒?task_id", "raw": data})

    record_id = str(uuid.uuid4())
    store.add(
        {
            "id": record_id,
            "created_at": store.now_str(),
            "task_id": task_id,
            "status": task_status,
            "image_url": image_url,
            "video_url": video_url,
            "mode": mode,
            "watermark": watermark,
            "owner_user_id": user.id,
            "owner_username": user.username,
            "duration_seconds": round(duration_seconds, 3),
            "coins_cost": cost_coins,
            "result_video_url": None,
            "local_saved": False,
            "local_file": None,
            "error": None,
            "charged": True,
            "refunded": False,
        }
    )
    db.add_usage_log(user_id=user.id, task_id=task_id, mode=mode, duration_seconds=float(duration_seconds), coins_cost=float(cost_coins), note="precharge")

    return {
        "ok": True,
        "record_id": record_id,
        "task_id": task_id,
        "task_status": task_status,
        "duration_seconds": round(duration_seconds, 3),
        "coins_cost": cost_coins,
        "request_id": data.get("request_id"),
    }


@router.get("/api/task/{task_id}")
async def query_task(request: Request, task_id: str, authorization: Optional[str] = Header(default=None)):
    _, db, store, client, _, _ = _state(request)
    user = _current_user(request, authorization)
    record = store.get_by_task_id(task_id)
    if not record:
        raise HTTPException(status_code=404, detail="任务不存在")
    if (not user.is_admin) and int(record.get("owner_user_id", -1)) != user.id:
        raise HTTPException(status_code=403, detail="鏃犳潈闄愭煡鐪嬭浠诲姟")

    data = await client.query_task(task_id)
    output = data.get("output", {})
    task_status = output.get("task_status", "UNKNOWN")
    results = output.get("results") or {}
    video_url = results.get("video_url")

    updates = {"status": task_status}
    if task_status == "SUCCEEDED" and video_url:
        updates["result_video_url"] = video_url
        updates["error"] = None
    if task_status in {"FAILED", "CANCELED", "UNKNOWN"}:
        updates["error"] = data.get("message") or data.get("code")
        if record.get("charged") and (not record.get("refunded")):
            coins = float(record.get("coins_cost", 0.0))
            try:
                db.change_coins(int(record["owner_user_id"]), coins)
                updates["refunded"] = True
                updates["refund_at"] = store.now_str()
                db.add_usage_log(
                    user_id=int(record["owner_user_id"]),
                    task_id=task_id,
                    mode=str(record.get("mode", "wan-std")),
                    duration_seconds=float(record.get("duration_seconds", 0)),
                    coins_cost=-coins,
                    note="refund_after_failure",
                )
            except Exception:
                updates["error"] = f"{updates['error']} | 閫€娆惧け璐ラ渶浜哄伐澶勭悊"

    store.update_by_task_id(task_id, updates)
    return {"ok": True, "task_id": task_id, "task_status": task_status, "video_url": video_url, "raw": data}


@router.post("/api/save/{record_id}")
async def save_video(request: Request, record_id: str, authorization: Optional[str] = Header(default=None)):
    settings, _, store, client, _, _ = _state(request)
    user = _current_user(request, authorization)
    record = store.get_by_id(record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在或已过24小时")
    if (not user.is_admin) and int(record.get("owner_user_id", -1)) != user.id:
        raise HTTPException(status_code=403, detail="无权限保存该记录")

    save_path, updated = await _ensure_record_saved_video(settings, store, client, record_id, record)
    return {"ok": True, "record_id": record_id, "local_path": str(save_path), "download_url": f"/outputs/{save_path.name}", "record": updated}


@router.get("/api/download/{record_id}")
async def download_video(request: Request, record_id: str, authorization: Optional[str] = Header(default=None)):
    settings, _, store, client, _, _ = _state(request)
    user = _current_user(request, authorization)
    record = store.get_by_id(record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在或已过24小时")
    if (not user.is_admin) and int(record.get("owner_user_id", -1)) != user.id:
        raise HTTPException(status_code=403, detail="无权限下载该记录")

    save_path, _ = await _ensure_record_saved_video(settings, store, client, record_id, record)
    return FileResponse(path=str(save_path), filename=save_path.name, media_type="video/mp4")
@router.get("/api/records")
async def list_records(request: Request, authorization: Optional[str] = Header(default=None)):
    _, _, store, _, _, _ = _state(request)
    user = _current_user(request, authorization)
    records = store.list_recent(owner_user_id=user.id, is_admin=bool(user.is_admin))
    return {"ok": True, "records": records}


INDEX_HTML = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>VideoMagic 鎺у埗鍙?/title>
  <style>
    :root { --bg:#f6f8fc;--card:rgba(255,255,255,.86);--line:#d7e1f0;--text:#0f1f3a;--muted:#5f7394;--primary:#1677ff;--primary2:#1ea7ff;--err:#d33d3d;--shadow:0 12px 26px rgba(15,38,84,.12);}
    *{box-sizing:border-box}
    body{margin:0;color:var(--text);font-family:"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;background:radial-gradient(900px 380px at 8% -8%,#dbeeff 0,transparent 60%),radial-gradient(760px 400px at 92% -7%,#dff8ef 0,transparent 62%),linear-gradient(180deg,#f5f8ff 0%,#eef4ff 100%);min-height:100vh}
    .shell{max-width:1220px;margin:18px auto;padding:0 14px}
    .card{background:var(--card);border:1px solid var(--line);border-radius:16px;box-shadow:var(--shadow);padding:14px}
    .hero{display:flex;justify-content:space-between;gap:12px;align-items:center;margin-bottom:12px}
    .hero h1{margin:0;font-size:clamp(24px,2.3vw,34px)} .hero p{margin:6px 0 0;color:var(--muted);font-size:13px}
    .chip{border:1px solid #d4e7ff;padding:4px 10px;border-radius:999px;background:#f0f7ff;color:#255281;font-size:12px}
    .chip-row{display:flex;flex-wrap:wrap;gap:8px}
    .auth,.layout{display:grid;gap:12px;margin-bottom:12px}.auth{grid-template-columns:1.4fr .8fr}.layout{grid-template-columns:1fr 1fr}
    h2{margin:0 0 10px;font-size:18px}h3{margin:0 0 10px;font-size:16px}
    .row{margin-bottom:10px}label{display:block;margin-bottom:6px;color:#36577f;font-size:13px}
    input[type=file],input[type=text],input[type=number],select{width:100%;padding:10px;border:1px solid #ccdff7;border-radius:10px;background:#fafdff;color:#153152;outline:none}
    input:focus,select:focus{border-color:#6fa9ff;box-shadow:0 0 0 3px rgba(22,119,255,.14)}
    button{border:0;border-radius:10px;padding:10px 14px;color:#fff;background:linear-gradient(90deg,var(--primary),var(--primary2));cursor:pointer;font-weight:700}
    button.secondary{background:#62758f}button:disabled{opacity:.58;cursor:not-allowed}
    .actions{display:flex;gap:8px;flex-wrap:wrap}
    .status{border:1px solid #d7e7ff;background:#f2f8ff;border-radius:10px;padding:8px 10px;color:#294a73;font-size:13px;white-space:pre-wrap}
    .status.err{border-color:#ffc9c9;background:#fff3f3;color:#b13737}
    .note{color:var(--muted);font-size:12px;line-height:1.45}
    video{width:100%;min-height:280px;border-radius:10px;border:1px solid #d4e4f8;background:#0d1b2e}
    .records{display:grid;gap:9px;max-height:360px;overflow:auto}
    .item{border:1px solid #d8e5f8;border-radius:10px;padding:9px;background:#fbfdff;font-size:13px}
    .item-top{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:6px}
    .mono{font-family:Consolas,Monaco,monospace;color:#4a6790;font-size:12px}
    .pill{font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px;border:1px solid transparent}
    .pill.PENDING,.pill.RUNNING{color:#1f6da8;background:#ebf6ff;border-color:#bfe4ff}.pill.SUCCEEDED{color:#1f7f4f;background:#e9fbf2;border-color:#b7f2d8}.pill.FAILED,.pill.CANCELED,.pill.UNKNOWN{color:#b13e3e;background:#fff0f0;border-color:#ffcaca}
    .pay-qr{width:220px;max-width:100%;border-radius:12px;border:1px solid #d6e5f6;background:#fff;cursor:zoom-in;transition:transform .18s ease}.pay-qr:hover{transform:translateY(-1px) scale(1.01)}.zoom-mask{position:fixed;inset:0;background:rgba(8,20,38,.62);display:none;align-items:center;justify-content:center;padding:16px;z-index:40}.zoom-mask.open{display:flex}.zoom-card{max-width:min(86vw,760px);max-height:86vh;background:#fff;border-radius:14px;padding:10px;box-shadow:0 14px 34px rgba(0,0,0,.28)}.zoom-card img{max-width:100%;max-height:76vh;display:block;border-radius:10px}.zoom-close{position:absolute;top:16px;right:16px;border:0;background:#fff;color:#223;padding:8px 10px;border-radius:999px;cursor:pointer;font-weight:700}
    table{width:100%;border-collapse:collapse;font-size:13px}th,td{border-bottom:1px solid #e9eef7;padding:8px;text-align:left}th{color:#3f5f88;font-weight:600;background:#f5f9ff}
    a{color:#1668d1;text-decoration:none}a:hover{text-decoration:underline}
    @media (max-width:980px){.hero{flex-direction:column;align-items:flex-start}.auth,.layout{grid-template-columns:1fr}video{min-height:220px}}
  </style>
</head>
<body>
  <main class="shell">
    <section class="card hero">
      <div><h1>VideoMagic 鎺у埗鍙?/h1><p>鐭俊鐧诲綍 + 浜哄伐鍏呭€?+ 涓囩浉瑙嗛鎹汉锛堝厛楠屾椂闀垮啀鎵ｈ垂锛?/p></div>
      <div class="chip-row"><span class="chip">wan2.2-animate-mix</span><span class="chip">SMS Login Only</span><span class="chip">Manual Recharge</span></div>
    </section>
    <section class="auth">
      <article class="card">
        <h2>鐭俊鐧诲綍</h2>
        <div class="row"><label>鎵嬫満鍙?/label><input id="smsPhone" type="text" placeholder="渚嬪 13800138000" /></div>
        <div class="row" style="display:grid;grid-template-columns:1fr auto;gap:8px;"><div><label>楠岃瘉鐮?/label><input id="smsCode" type="text" placeholder="6浣嶉獙璇佺爜" /></div><div style="display:flex;align-items:flex-end;"><button id="btnSmsSend" class="secondary">鍙戦€侀獙璇佺爜</button></div></div>
        <div class="actions"><button id="btnSmsLogin">鐭俊鐧诲綍/娉ㄥ唽</button><button id="btnLogout" class="secondary">閫€鍑虹櫥褰?/button></div>
        <div id="authStatus" class="status" style="margin-top:10px;">鏈櫥褰?/div>
      </article>
      <article class="card">
        <h2>鍏呭€兼柟寮?/h2>
        <p class="note">缁熶竴鎵爜鏀粯锛屾敮浠樺悗閫氳繃缇よ亰鎴浘鑱旂郴绠＄悊鍛橈紝绠＄悊鍛樺湪鍚庡彴鎵嬪伐鍔犳甯冦€?/p>
        <img id="payQr" class="pay-qr" alt="支付二维码" /><div class="note" style="margin-top:8px;">点击二维码可放大查看</div>
      </article>
    </section>
    <section class="layout">
      <article class="card">
        <h2>瑙嗛鎹汉</h2>
        <div class="row"><label>浜虹墿鍥剧墖 (JPG/PNG)</label><input id="imageFile" type="file" accept=".jpg,.jpeg,.png" /></div>
        <div class="row"><label>鍙傝€冭棰?(MP4)</label><input id="videoFile" type="file" accept=".mp4" /></div>
        <div class="row"><label>妯″紡</label><select id="mode"><option value="wan-std">wan-std锛?娆у竷/绉掞級</option><option value="wan-pro">wan-pro锛?.5娆у竷/绉掞級</option></select></div>
        <div class="row"><label><input id="watermark" type="checkbox" checked /> 娣诲姞姘村嵃</label></div>
        <div class="actions row"><button id="btnStart">寮€濮嬫浛鎹?/button><button id="btnRefresh" class="secondary">鍒锋柊璁板綍</button></div>
        <div id="leftStatus" class="status">绛夊緟鎿嶄綔</div>
      </article>
      <article class="card">
        <h2>鐢熸垚缁撴灉</h2>
        <video id="resultVideo" controls></video>
        <div class="actions" style="margin-top:10px;"><button id="btnSave" disabled>保存到本地</button><button id="btnDownload" class="secondary" disabled>下载视频</button></div>
        <div id="rightStatus" class="status" style="margin-top:10px;">浠诲姟鏈紑濮?/div>
        <div id="savedLink" class="note" style="margin-top:8px;"></div>
      </article>
    </section>
    <section class="card" style="margin-bottom:12px;"><h3>24灏忔椂鍐呯敓鎴愯褰?/h3><div id="records" class="records"></div></section>
    <section id="adminCard" class="card" style="display:none;">
      <h3>绠＄悊鍛樺悗鍙帮紙鎵嬪伐鏀规甯冿級</h3>
      <div class="note">鍙互鐩存帴鐪嬪埌鐢ㄦ埛ID骞朵慨鏀规甯冧綑棰濄€?/div>
      <div style="overflow:auto;">
        <table><thead><tr><th>ID</th><th>鐢ㄦ埛鍚?/th><th>鎵嬫満鍙?/th><th>娆у竷</th><th>璋冩暣</th></tr></thead><tbody id="adminUsersBody"></tbody></table>
      </div>
      <div id="adminStatus" class="status">绠＄悊鍛樼姸鎬?/div>
    </section>
  </main><div id="qrZoomMask" class="zoom-mask"><button id="qrZoomClose" class="zoom-close">关闭</button><div class="zoom-card"><img id="qrZoomImage" alt="支付二维码放大图" /></div></div><script>
const leftStatus = document.getElementById("leftStatus");
const rightStatus = document.getElementById("rightStatus");
const resultVideo = document.getElementById("resultVideo");
const btnStart = document.getElementById("btnStart");
const btnSave = document.getElementById("btnSave");
const btnDownload = document.getElementById("btnDownload");
const btnRefresh = document.getElementById("btnRefresh");
const savedLink = document.getElementById("savedLink");
const authStatus = document.getElementById("authStatus");
const btnSmsSend = document.getElementById("btnSmsSend");
const btnSmsLogin = document.getElementById("btnSmsLogin");
const btnLogout = document.getElementById("btnLogout");
const adminCard = document.getElementById("adminCard");
const adminUsersBody = document.getElementById("adminUsersBody");
const adminStatus = document.getElementById("adminStatus");
const payQr = document.getElementById("payQr");
const qrZoomMask = document.getElementById("qrZoomMask");
const qrZoomClose = document.getElementById("qrZoomClose");
const qrZoomImage = document.getElementById("qrZoomImage");

let current = { taskId: null, recordId: null, timer: null };
let authToken = localStorage.getItem("access_token") || "";
let currentUser = null;

function setStatus(el, text, err = false) {
  el.textContent = text;
  el.classList.toggle("err", err);
}

function authHeaders() {
  const h = {};
  if (authToken) h.Authorization = `Bearer ${authToken}`;
  return h;
}

async function apiFetch(url, options = {}) {
  const headers = Object.assign({}, options.headers || {}, authHeaders());
  const res = await fetch(url, Object.assign({}, options, { headers }));
  let data = {};
  try {
    data = await res.json();
  } catch (_) {}
  if (!res.ok || (typeof data.ok !== "undefined" && !data.ok)) {
    const detail = data.detail ? JSON.stringify(data.detail) : JSON.stringify(data);
    throw new Error(detail || `HTTP ${res.status}`);
  }
  return data;
}

async function checkMe() {
  if (!authToken) {
    currentUser = null;
    authStatus.textContent = "未登录";
    adminCard.style.display = "none";
    return;
  }
  try {
    const data = await apiFetch("/api/users/me");
    currentUser = data.user;
    authStatus.textContent = `已登录：${currentUser.username}（ID:${currentUser.id}） 欧布：${Number(currentUser.coins || 0).toFixed(2)} ${currentUser.is_admin ? "| 管理员" : ""}`;
    if (currentUser.is_admin) {
      adminCard.style.display = "block";
      await loadAdminUsers();
    } else {
      adminCard.style.display = "none";
    }
  } catch (_) {
    authToken = "";
    currentUser = null;
    localStorage.removeItem("access_token");
    authStatus.textContent = "登录状态已失效";
    adminCard.style.display = "none";
  }
}

async function loadPaymentInfo() {
  try {
    const data = await apiFetch("/api/payment/info", { headers: {} });
    payQr.src = data.qr_image_url;
  } catch (_) {
    payQr.alt = "支付信息加载失败";
  }
}

function initQrZoom() {
  payQr.addEventListener("click", () => {
    if (!payQr.src) return;
    qrZoomImage.src = payQr.src;
    qrZoomMask.classList.add("open");
  });
  qrZoomClose.addEventListener("click", () => qrZoomMask.classList.remove("open"));
  qrZoomMask.addEventListener("click", (e) => {
    if (e.target === qrZoomMask) qrZoomMask.classList.remove("open");
  });
}

async function loadAdminUsers() {
  try {
    const data = await apiFetch("/api/admin/users");
    const users = data.users || [];
    adminUsersBody.innerHTML = users
      .map(
        (u) => `<tr><td>${u.id}</td><td>${u.username}</td><td>${u.phone || "-"}</td><td>${Number(u.coins || 0).toFixed(2)}</td><td><input id="coins_${u.id}" type="number" step="0.1" style="width:100px;padding:6px;border:1px solid #d7e1f0;border-radius:8px;" placeholder="设置值" /><button data-id="${u.id}" class="set-coin-btn" style="padding:6px 10px;font-size:12px;">设定</button><button data-id="${u.id}" data-delta="10" class="add-coin-btn secondary" style="padding:6px 10px;font-size:12px;">+10</button></td></tr>`
      )
      .join("");

    document.querySelectorAll(".set-coin-btn").forEach((btn) => {
      btn.onclick = async () => {
        const uid = btn.getAttribute("data-id");
        const input = document.getElementById(`coins_${uid}`);
        const value = input && input.value ? Number(input.value) : NaN;
        if (Number.isNaN(value)) {
          setStatus(adminStatus, "请输入有效欧布数值", true);
          return;
        }
        const fd = new FormData();
        fd.append("set_coins", String(value));
        fd.append("note", "manual_set");
        await apiFetch(`/api/admin/users/${uid}/coins`, { method: "POST", body: fd });
        setStatus(adminStatus, `已设置用户 ${uid} 欧布为 ${value}`);
        await checkMe();
      };
    });

    document.querySelectorAll(".add-coin-btn").forEach((btn) => {
      btn.onclick = async () => {
        const uid = btn.getAttribute("data-id");
        const delta = btn.getAttribute("data-delta") || "10";
        const fd = new FormData();
        fd.append("delta_coins", String(delta));
        fd.append("note", "manual_add");
        await apiFetch(`/api/admin/users/${uid}/coins`, { method: "POST", body: fd });
        setStatus(adminStatus, `已为用户 ${uid} 增加 ${delta} 欧布`);
        await checkMe();
      };
    });
  } catch (e) {
    setStatus(adminStatus, `后台加载失败: ${e.message}`, true);
  }
}

async function uploadFile(endpoint, file) {
  const fd = new FormData();
  fd.append("file", file);
  return await apiFetch(endpoint, { method: "POST", body: fd });
}

function statusPill(status) {
  const s = status || "UNKNOWN";
  return `<span class="pill ${s}">${s}</span>`;
}

async function loadRecords() {
  const box = document.getElementById("records");
  box.innerHTML = '<div class="note">加载中...</div>';
  if (!authToken) {
    box.innerHTML = '<div class="note">请先登录</div>';
    return;
  }

  try {
    const data = await apiFetch("/api/records");
    const records = data.records || [];
    if (!records.length) {
      box.innerHTML = '<div class="note">暂无记录</div>';
      return;
    }

    box.innerHTML = records
      .map((r) => {
        const preview = r.result_video_url
          ? `<a target="_blank" href="${r.result_video_url}">临时在线预览（24h）</a>`
          : "N/A";
        const local = r.local_saved && r.local_file
          ? `<a target="_blank" href="/outputs/${r.local_file}">已保存文件：${r.local_file}</a>`
          : "未保存";
        const safeDownload = `<a href="/api/download/${encodeURIComponent(r.id)}">安全下载</a>`;

        return `<div class="item"><div class="item-top"><strong>${r.created_at}</strong>${statusPill(
          r.status
        )}</div><div class="mono">task: ${r.task_id}</div><div>模式: ${r.mode} | 视频秒数: ${Number(
          r.duration_seconds || 0
        ).toFixed(2)} | 消耗欧布: ${Number(r.coins_cost || 0).toFixed(2)}</div><div>预览: ${preview}</div><div>保存: ${local} | ${safeDownload}</div></div>`;
      })
      .join("");
  } catch (e) {
    box.innerHTML = `<div class="status err">${e.message}</div>`;
  }
}

function stopPolling() {
  if (current.timer) {
    clearInterval(current.timer);
    current.timer = null;
  }
}

function startPolling() {
  stopPolling();
  current.timer = setInterval(async () => {
    try {
      const data = await apiFetch(`/api/task/${encodeURIComponent(current.taskId)}`);
      setStatus(rightStatus, `任务状态: ${data.task_status}`);

      if (data.task_status === "SUCCEEDED") {
        stopPolling();
        resultVideo.src = data.video_url || "";
        btnSave.disabled = !data.video_url;
        btnDownload.disabled = !data.video_url;
        setStatus(rightStatus, "任务成功，已可预览。建议立即保存或下载（临时链接24小时过期）。");
        await loadRecords();
        await checkMe();
      }

      if (["FAILED", "CANCELED", "UNKNOWN"].includes(data.task_status)) {
        stopPolling();
        setStatus(rightStatus, `任务结束: ${data.task_status}\n${JSON.stringify(data.raw)}`, true);
        await loadRecords();
        await checkMe();
      }
    } catch (e) {
      stopPolling();
      setStatus(rightStatus, `轮询失败: ${e.message}`, true);
    }
  }, 10000);
}

btnSmsSend.addEventListener("click", async () => {
  try {
    const fd = new FormData();
    fd.append("phone", document.getElementById("smsPhone").value.trim());
    const data = await apiFetch("/api/auth/sms/send", { method: "POST", body: fd, headers: {} });
    const debug = data.debug_code ? `（本地验证码: ${data.debug_code}）` : "";
    authStatus.textContent = `验证码已发送${debug}`;
  } catch (e) {
    authStatus.textContent = `发送失败: ${e.message}`;
  }
});

btnSmsLogin.addEventListener("click", async () => {
  try {
    const fd = new FormData();
    fd.append("phone", document.getElementById("smsPhone").value.trim());
    fd.append("code", document.getElementById("smsCode").value.trim());
    const data = await apiFetch("/api/auth/sms/login", { method: "POST", body: fd, headers: {} });
    authToken = data.access_token || "";
    localStorage.setItem("access_token", authToken);
    await checkMe();
    await loadRecords();
  } catch (e) {
    authStatus.textContent = `登录失败: ${e.message}`;
  }
});

btnLogout.addEventListener("click", () => {
  authToken = "";
  currentUser = null;
  localStorage.removeItem("access_token");
  setStatus(leftStatus, "已退出登录");
  setStatus(rightStatus, "任务未开始");
  authStatus.textContent = "未登录";
  adminCard.style.display = "none";
});

btnStart.addEventListener("click", async () => {
  if (!authToken) {
    setStatus(leftStatus, "请先登录", true);
    return;
  }

  const imageFile = document.getElementById("imageFile").files[0];
  const videoFile = document.getElementById("videoFile").files[0];
  if (!imageFile || !videoFile) {
    setStatus(leftStatus, "请先选择图片和视频", true);
    return;
  }

  btnStart.disabled = true;
  btnSave.disabled = true;
  btnDownload.disabled = true;
  savedLink.textContent = "";
  resultVideo.removeAttribute("src");
  resultVideo.load();
  stopPolling();

  try {
    setStatus(leftStatus, "上传图片中...");
    const img = await uploadFile("/api/upload/image", imageFile);
    setStatus(leftStatus, "上传视频中...");
    const vid = await uploadFile("/api/upload/video", videoFile);

    const fd = new FormData();
    fd.append("image_url", img.file_url);
    fd.append("video_url", vid.file_url);
    fd.append("mode", document.getElementById("mode").value);
    fd.append("watermark", document.getElementById("watermark").checked ? "true" : "false");

    setStatus(leftStatus, "创建任务中...");
    const data = await apiFetch("/api/start", { method: "POST", body: fd });
    current.taskId = data.task_id;
    current.recordId = data.record_id;

    setStatus(
      leftStatus,
      `任务已创建\ntask_id=${data.task_id}\n视频秒数=${data.duration_seconds}\n预计消耗欧布=${data.coins_cost}`
    );
    setStatus(rightStatus, `任务状态: ${data.task_status}，轮询中...`);
    startPolling();
    await loadRecords();
    await checkMe();
  } catch (e) {
    setStatus(leftStatus, `开始失败: ${e.message}`, true);
  } finally {
    btnStart.disabled = false;
  }
});

btnSave.addEventListener("click", async () => {
  if (!current.recordId) {
    setStatus(rightStatus, "无可保存记录", true);
    return;
  }

  btnSave.disabled = true;
  try {
    setStatus(rightStatus, "保存到本地中...");
    const data = await apiFetch(`/api/save/${encodeURIComponent(current.recordId)}`, { method: "POST" });
    savedLink.innerHTML = `已保存：<a target="_blank" href="${data.download_url}">${data.download_url}</a> | <a href="/api/download/${encodeURIComponent(current.recordId)}">安全下载</a>`;
    btnDownload.disabled = false;
    setStatus(rightStatus, "保存成功");
    await loadRecords();
  } catch (e) {
    setStatus(rightStatus, `保存失败: ${e.message}`, true);
  } finally {
    btnSave.disabled = false;
  }
});

btnDownload.addEventListener("click", async () => {
  if (!current.recordId) {
    setStatus(rightStatus, "无可下载记录", true);
    return;
  }
  setStatus(rightStatus, "正在准备下载...");
  window.location.href = `/api/download/${encodeURIComponent(current.recordId)}`;
});

btnRefresh.addEventListener("click", loadRecords);
loadPaymentInfo();
initQrZoom();
checkMe().then(loadRecords);
</script>
</body>
</html>
"""

