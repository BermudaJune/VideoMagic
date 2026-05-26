# API 文档

## 认证

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/auth/sms/send` | 发送短信验证码 |
| POST | `/api/auth/sms/login` | 验证短信并登录 / 自动注册 |

## 用户

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/users/me` | 获取当前用户信息 |
| GET | `/api/users/usage` | 获取当前用户使用记录 |

## 支付

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/payment/info` | 获取固定收款二维码信息 |

## 管理员

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/admin/users` | 用户列表 |
| POST | `/api/admin/users/{user_id}/coins` | 手工增减 / 设定欧布 |
| GET | `/api/admin/coin-logs` | 欧布变更记录 |

## 视频处理

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/upload/image` | 上传人物图片 |
| POST | `/api/upload/video` | 上传参考视频并解析时长 |
| POST | `/api/start` | 创建视频换人任务 |
| GET | `/api/task/{task_id}` | 查询任务状态 |
| POST | `/api/save/{record_id}` | 保存结果到本地 `outputs/` |
| GET | `/api/download/{record_id}` | 直接下载本地保存的视频 |
| GET | `/api/records` | 最近记录列表 |

### `/api/start` 请求体

- `image_url`
- `video_url`
- `mode`: `wan-std` / `wan-pro`
- `watermark`: `true` / `false`

### 约定

- 所有受保护接口都需要 `Authorization: Bearer <token>`
- 上传文件必须能通过 `PUBLIC_BASE_URL` 被 DashScope 拉取
- `GET /api/task/{task_id}` 成功后返回临时 `video_url`

## QA

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/qa/ask` | 知识库问答 / 链接摘要 / 用户信息查询 |

### `/api/v1/qa/ask`

请求体：

- `question`
- `user_id`（可选）

返回：

- `answer`
- `sources`
- `used_tool`
