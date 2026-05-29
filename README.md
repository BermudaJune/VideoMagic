# 主项目说明（仅保留 video-ai-platform）

此目录不再作为运行项目使用。

唯一主项目：`D:\A实习A\video-ai-platform`

## 启动（Windows）

1) 启动后端
```powershell
cd D:\A实习A\video-ai-platform\backend
uvicorn app.main:app --reload --port 8000
```

2) 启动前端（新终端）
```powershell
cd D:\A实习A\video-ai-platform\frontend
python -m http.server 8080
```

3) （可选）启动 Celery（新终端）
```powershell
cd D:\A实习A\video-ai-platform\backend
python -m celery -A app.tasks.celery_app.celery_app worker --pool=solo --loglevel=info
```

## 访问地址

- 前端首页：`http://127.0.0.1:8080`
- 后端文档：`http://127.0.0.1:8000/docs`
- 后端健康检查：`http://127.0.0.1:8000/health`

## 默认账号

- 管理员：`Bermuda / 1234567890`
- 普通用户：`bermuda / 1234567890`

> 说明：后续所有修改与运行，请统一在 `video-ai-platform` 目录进行。
