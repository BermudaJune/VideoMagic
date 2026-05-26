# Docker 部署教程（前后端）

本教程基于当前项目，目标是：

- 后端：FastAPI 用 Docker 部署
- 前端：Nginx 静态页部署
- 对外入口：`http://你的服务器IP/`

## 1. 服务器准备

建议环境：

- Ubuntu 22.04 / Debian 12
- 2C4G 起步
- 已开放端口：`80`（HTTP）

安装 Docker 与 Compose（Linux）：

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-plugin
sudo systemctl enable docker
sudo systemctl start docker
docker --version
docker compose version
```

## 2. 上传项目

把整个 `VideoMagic` 目录上传到服务器，例如：

```bash
scp -r ./VideoMagic root@YOUR_SERVER_IP:/opt/
```

服务器上进入项目：

```bash
cd /opt/VideoMagic
```

如果你使用本地打包产物（推荐）：

1. 本地执行：
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\package-release.ps1
```
2. 上传最新 `release/videomagic_release_*.zip` 到服务器并解压
3. 进入解压目录下的 `backend/`，后续命令都在这个目录执行

## 3. 配置环境变量

创建 `.env`：

```bash
cp .env.deploy.example .env
```

至少修改以下配置：

- `DASHSCOPE_API_KEY=你的百炼Key`
- `JWT_SECRET=改成复杂随机串`
- `PUBLIC_BASE_URL=http://你的域名或IP`
- `SMS_DEV_MODE=false`（生产建议）
- `MANUAL_PAYMENT_QR_URL=你的收款码图片URL`
- `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`
- `LLM_BASE_URL` / `LLM_MODEL`

## 4. 一键启动（前后端）

```bash
docker compose up -d --build
```

查看状态：

```bash
docker compose ps
docker compose logs -f backend
docker compose logs -f frontend
```

访问：

- 首页：`http://你的IP/`
- 控制台：`http://你的IP/console`
- 文档：`http://你的IP/docs`

## 5. 数据持久化说明

`docker-compose.yml` 已挂载：

- `./data -> /app/data`
- `./uploads -> /app/uploads`
- `./outputs -> /app/outputs`

重启容器不会丢失数据库、上传和导出文件。

## 6. 停止与更新

停止：

```bash
docker compose down
```

更新代码后重建：

```bash
docker compose up -d --build
```

## 7. 一键打包（本地）

项目内已提供打包脚本：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\package-release.ps1
```

产物在 `release/` 目录，包含：

- `backend/`（完整可部署目录，含前后端 Docker 文件）
- `frontend/`（前端 Nginx 配置）
- `videomagic_release_*.zip`（可直接传服务器）

## 8. 常见问题

1. 上传后调用失败：`URL 不是公网可访问地址`
- 确认 `PUBLIC_BASE_URL` 是服务器公网域名/IP，且能访问 `/uploads/...`

2. 视频下载不安全
- 优先通过 `/api/download/{record_id}` 下载（后端转存后下载）

3. `SMS` 还在本地模式
- 把 `SMS_DEV_MODE=false` 并配置阿里云短信参数
