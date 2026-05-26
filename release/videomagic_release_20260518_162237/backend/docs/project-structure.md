# 项目结构说明

## 顶层目录

```text
VideoMagic/
├─ app.py                  # 应用入口
├─ videomagic/             # 主业务后端
├─ app/                    # QA 助手模块
├─ docs/                   # 文档
├─ data/                   # SQLite / 知识索引 / 运行数据
├─ uploads/                # 用户上传文件
├─ outputs/                # 已保存的视频文件
├─ scripts/                # 辅助脚本
├─ tests/                  # 测试
└─ *.html                  # 首页 / 登录 / 工作台 / 后台原型页
```

## 关键模块

### `videomagic/`

- `application.py`：FastAPI 应用创建、静态目录挂载、默认管理员初始化
- `config.py`：环境变量读取
- `routers/api.py`：首页、登录、上传、任务、下载、后台接口
- `services/`：短信、DashScope、认证服务
- `storage/`：SQLite 数据存储与记录存储
- `utils.py`：URL、时长解析、文件名处理

### `app/`

- `app/api/v1/qa.py`：QA 问答接口
- `app/qa/tools.py`：知识库检索、用户信息工具

### `docs/`

- `README.md`：项目总览
- `api.md`：接口说明
- `ux-flow.md`：使用流程
- `面试介绍.md`：面试讲解稿
