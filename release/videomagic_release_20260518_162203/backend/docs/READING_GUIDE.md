# 阅读顺序

## 建议顺序

1. `app.py`
2. `videomagic/application.py`
3. `videomagic/config.py`
4. `videomagic/routers/api.py`
5. `videomagic/storage/db_store.py`
6. `videomagic/utils.py`
7. `app/api/v1/qa.py`
8. `app/qa/tools.py`

## 每个文件看什么

### 1) `app.py`

- 启动入口
- Uvicorn 运行方式

### 2) `videomagic/application.py`

- 应用初始化
- 默认管理员
- 静态目录挂载

### 3) `videomagic/config.py`

- 环境变量
- 公网地址
- 短信 / QA / 任务配置

### 4) `videomagic/routers/api.py`

- 页面路由
- 登录
- 上传
- 任务提交流程
- 保存 / 下载
- 后台管理

### 5) `videomagic/storage/db_store.py`

- SQLite 表结构
- 用户与欧布
- 短信验证码
- 使用记录

### 6) `videomagic/utils.py`

- 公网 URL 拼接
- MP4 时长解析
- 文件安全处理

### 7) `app/api/v1/qa.py`

- QA 问答流程
- 文档检索
- 链接摘要
- LLM 调用

### 8) `app/qa/tools.py`

- 本地知识库搜索
- 用户信息工具

## 重点理解

- 先扣费，后创建任务
- 任务失败自动退款
- 管理员和普通用户权限分开
- QA 不是纯聊天，而是“文档 + 业务 + 大模型”的组合
