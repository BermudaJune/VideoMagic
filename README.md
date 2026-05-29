# VideoMagic

一个可运行的「视频换人 + 短信登录 + 人工充值 + QA 小助手」平台。
<img width="1805" height="851" alt="image" src="https://github.com/user-attachments/assets/4dcacf38-af9e-4cab-86bf-744f266c298a" />
<img width="1810" height="726" alt="image" src="https://github.com/user-attachments/assets/931cff70-f1c3-46ed-9439-35ff88751c95" />
<img width="1332" height="858" alt="image" src="https://github.com/user-attachments/assets/77734932-55f2-4bc0-84c5-fcf1aedf1bff" />
<img width="1812" height="842" alt="image" src="https://github.com/user-attachments/assets/8a592f6b-aa45-48ed-9784-cf515934b7bc" />
<img width="1820" height="843" alt="image" src="https://github.com/user-attachments/assets/28f86ac4-2061-49f2-9c75-0d2bbffba96e" />
<img width="1799" height="877" alt="image" src="https://github.com/user-attachments/assets/ddd2e1a3-3d8b-4d64-870f-ab9559824e35" />





## 当前版本定位

- 仅保留短信验证码登录
- 支付改为固定二维码展示，充值由管理员后台手工加欧布
- 创作台负责视频生成，后台负责用户与权限管理
- QA 助手支持本地知识库检索 + 链接摘要 + LLM 对话

## 核心功能

- 短信登录 / 自动注册
- 管理员与普通用户分权
- 图片 + 视频上传
- 阿里云百炼万相视频换人异步调用
- 任务轮询、预览、保存、下载
- 真实视频秒数计费
- 失败自动退款
- QA 悬浮助手

## 目录结构

```text
VideoMagic/
├─ app.py
├─ videomagic/
├─ app/qa/
├─ docs/
├─ data/
├─ uploads/
├─ outputs/
├─ scripts/
├─ tests/
├─ shouye.html
├─ degnlu.html
├─ gongzuotai.html
└─ houtai.html
```

## 一键启动 / 停止

```powershell
# 启动后端
powershell -ExecutionPolicy Bypass -File .\scripts\start-all.ps1

# 启动后端 + cloudflared 公网隧道
powershell -ExecutionPolicy Bypass -File .\scripts\start-all.ps1 -WithTunnel

# 停止当前服务
powershell -ExecutionPolicy Bypass -File .\scripts\stop-all.ps1
```

## 手动启动

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python app.py
```

访问地址：

- 首页：`http://127.0.0.1:8000/`
- 创作台：`http://127.0.0.1:8000/console`
- 接口文档：`http://127.0.0.1:8000/docs`

## Docker 部署（前后端）

本项目已提供：

- `Dockerfile.backend`（后端 FastAPI）
- `Dockerfile.frontend`（前端 Nginx）
- `docker-compose.yml`（一键编排）

启动：

```bash
docker compose up -d --build
```

停止：

```bash
docker compose down
```

完整教程见：[`docs/deployment-docker.md`](docs/deployment-docker.md)

## 一键打包发布包

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\package-release.ps1
```

产物在 `release/`，可直接上传到服务器部署。

## 环境变量

重点配置：

- `DASHSCOPE_API_KEY`
- `PUBLIC_BASE_URL`
- `JWT_SECRET`
- `SMS_DEV_MODE`
- `MANUAL_PAYMENT_QR_URL`
- `ADMIN_SEED_PHONE`
- `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`
- `LLM_BASE_URL`
- `LLM_MODEL`

说明：

- 本地调试视频上传后，`PUBLIC_BASE_URL` 建议配置为 cloudflared / ngrok 外网地址
- `SMS_DEV_MODE=true` 时会返回调试验证码，便于本地测试

## 主要接口

### 认证

- `POST /api/auth/sms/send`
- `POST /api/auth/sms/login`

### 用户

- `GET /api/users/me`
- `GET /api/users/usage`

### 支付展示

- `GET /api/payment/info`

### 管理员

- `GET /api/admin/users`
- `POST /api/admin/users/{user_id}/coins`
- `GET /api/admin/coin-logs`

### 视频

- `POST /api/upload/image`
- `POST /api/upload/video`
- `POST /api/start`
- `GET /api/task/{task_id}`
- `POST /api/save/{record_id}`
- `GET /api/download/{record_id}`
- `GET /api/records`

### QA

- `POST /api/v1/qa/ask`

## 计费规则

- `wan-std`：按视频真实秒数扣欧布
- `wan-pro`：按 `秒数 × 1.5` 扣欧布
- 扣费前先检查余额
- 任务失败后自动退款

## QA 知识库

把文档放到 `docs/` 后执行：

```bash
python ingest_docs.py
```

系统会生成 `data/knowledge_index.json`，QA 助手即可基于本地文档回答问题。

## 初始账号密码

管理员：Bermuda / 1234567890
普通用户：bermuda / 1234567890

## 面试材料

- 项目介绍：[`docs/面试介绍.md`](docs/面试介绍.md)
- 接口说明：[`docs/api.md`](docs/api.md)
- 结构说明：[`docs/project-structure.md`](docs/project-structure.md)
- 使用流程：[`docs/ux-flow.md`](docs/ux-flow.md)
- 开发说明：[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md)
- 阅读顺序：[`docs/READING_GUIDE.md`](docs/READING_GUIDE.md)
