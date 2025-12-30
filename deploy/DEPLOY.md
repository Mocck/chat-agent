# Chat Agent 系统部署文档

## 项目架构

本项目是一个基于 Django + Vue 3 + RAG 的智能对话系统，采用 Docker Compose 进行容器化部署。

### 技术栈

**后端**
- Django 5.2.6 + Django REST Framework
- Django Channels (WebSocket 支持)
- Celery (异步任务)
- RAG (检索增强生成): LangChain + FAISS + HuggingFace Embeddings
- OpenAI API (通义千问模型)

**前端**
- Vue 3 + Vue Router
- Vite 构建工具
- Tailwind CSS
- Axios

**基础设施**
- MySQL 8 (数据库)
- Redis 7 (缓存 + Celery Broker + Channels Layer)
- Nginx (反向代理 + 静态文件服务)
- PHPMyAdmin (数据库管理)

### 系统架构图

```
┌─────────────┐
│   浏览器     │
└──────┬──────┘
       │ :80
       ▼
┌─────────────────────────────────┐
│  Nginx (web-admin 容器)          │
│  - 静态文件服务 (Vue SPA)         │
│  - /api/* → backend:8080        │
│  - /ws/* → backend:8080 (WS)    │
└──────┬──────────────────────────┘
       │
       ▼
┌─────────────────────────────────┐
│  Django Backend (:8080)          │
│  - REST API                      │
│  - WebSocket (Channels)          │
│  - RAG 检索                       │
│  - Celery Worker                 │
└──┬────────┬────────┬─────────────┘
   │        │        │
   ▼        ▼        ▼
┌──────┐ ┌──────┐ ┌──────┐
│MySQL │ │Redis │ │FAISS │
│:3306 │ │:6379 │ │Vector│
└──────┘ └──────┘ └──────┘
```

## 快速开始

### 1. 环境准备

确保已安装:
- Docker 20.10+
- Docker Compose 2.0+

### 2. 配置环境变量

编辑 `deploy/.env` 文件:

```bash
# 项目名称
PROJECT_NAME=chat-agent

# 数据库配置
MYSQL_DATABASE=agent_db
MYSQL_HOST=mysql
MYSQL_USER=root
MYSQL_ROOT_PASSWORD=your_password_here
MYSQL_PORT=3306

# Redis 配置
REDIS_HOST=redis
REDIS_PORT=6379
REDIS_PASSWORD=your_redis_password

# Django 配置
DJANGO_SECRET_KEY=your_secret_key_here
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=*
DJANGO_BACKEND_PORT=8080

# AI 模型配置
DASHSCOPE_API_KEY=your_dashscope_api_key

# 端口配置
WEB_ADMIN_PORT=80
PHPMYADMIN_PORT=8081

# 时区
TZ=Asia/Shanghai
```

### 3. 启动服务

**方式一：使用 Makefile（推荐）**

```bash
cd deploy
make deploy    # 一键部署（构建+启动+数据库迁移）
```

**方式二：使用 deploy.sh 脚本**

```bash
cd deploy
bash deploy.sh  # 自动化部署脚本（Linux/macOS/WSL）
```

**方式三：使用 Docker Compose**

```bash
cd deploy
docker-compose up -d
```

**Makefile 常用命令**:
```bash
make help           # 查看所有可用命令
make deploy         # 一键部署
make start          # 启动服务
make stop           # 停止服务
make restart        # 重启服务
make logs           # 查看所有日志
make logs-backend   # 查看后端日志
make ps             # 查看服务状态
make backup         # 备份数据库
```

### 4. 初始化数据库

数据库会在首次启动时自动初始化（通过 `database/init/init.sql`）。

如需手动迁移:

```bash
docker exec -it backend python manage.py migrate
docker exec -it backend python manage.py createsuperuser
```

### 5. 访问系统

- **前端应用**: http://localhost
- **后端 API**: http://localhost:8080/api/
- **PHPMyAdmin**: http://localhost:8081
- **WebSocket**: ws://localhost/ws/

## 核心功能

### 1. 知识库系统 (RAG)

系统集成了 RAG (Retrieval-Augmented Generation) 功能，可以基于向量数据库检索相关文档来增强 AI 回答。

**工作流程**:
1. 用户发送消息
2. 系统使用 FAISS 向量数据库检索相关文档 (Top-3)
3. 将检索到的文档作为上下文注入到 LLM prompt
4. LLM 基于上下文生成回答
5. 通过 WebSocket 流式返回结果

**相关文件**:
- `backend/rag_service/rag_loader.py` - 向量数据库加载
- `backend/chat/stream_views.py` - RAG 集成逻辑

### 2. 实时对话 (WebSocket)

使用 Django Channels 实现 WebSocket 连接，支持流式响应。

**连接流程**:
```javascript
// 前端连接示例
const ws = new WebSocket('ws://localhost/ws/chat/')
ws.onmessage = (event) => {
  const data = JSON.parse(event.data)
  // 处理流式消息
}
```

**相关文件**:
- `backend/chat/consumers.py` - WebSocket 消费者
- `backend/backend/asgi.py` - ASGI 路由配置

### 3. 异步任务 (Celery)

使用 Celery + Redis 处理异步任务（如邮件发送、数据处理等）。

**启动 Celery Worker**:
```bash
docker exec -it backend celery -A backend worker -l info
```

### 4. 用户权限管理

基于 Django REST Framework + JWT 实现用户认证和权限管理。

**认证方式**:
- Cookie-based JWT (浏览器)
- Header-based JWT (API 调用)

**相关文件**:
- `backend/user_management/authentication.py`
- `backend/user_management/views.py`

### 5. 动态菜单系统

基于用户角色动态生成菜单，支持多级菜单。

**API 端点**: `GET /api/users/menus/`

## 部署架构详解

### Nginx 配置

Nginx 在 `web-admin` 容器中运行，负责:

1. **静态文件服务**: 提供 Vue 构建后的静态文件
2. **API 代理**: 将 `/api/*` 请求转发到 `backend:8080`
3. **WebSocket 代理**: 将 `/ws/*` 请求升级为 WebSocket 连接

**关键配置** (`web-admin/nginx.conf`):

```nginx
# API 代理
location /api/ {
    proxy_pass http://backend:8080/api/;
    proxy_set_header Host $http_host;
    proxy_set_header X-Real-IP $remote_addr;
}

# WebSocket 代理
location /ws/ {
    proxy_pass http://backend:8080/ws/;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_read_timeout 86400;
}
```

### 数据持久化

使用 Docker Volume 持久化数据:

```yaml
volumes:
  mysql-data:        # MySQL 数据
  redis_data:        # Redis 数据
```

### 网络配置

所有容器在同一个 Docker 网络 (`app-network`) 中，可以通过容器名互相访问:

- `mysql:3306`
- `redis:6379`
- `backend:8080`

## 常见问题

### 1. 前端请求 API 返回 404

**原因**: Vite 代理只在开发环境生效，生产环境需要 Nginx 代理。

**解决**: 确保 `web-admin/nginx.conf` 中配置了 `/api/` 代理。

### 2. WebSocket 连接失败

**检查**:
1. Nginx 是否配置了 WebSocket 升级
2. Django Channels 是否正确配置 Redis 作为 Channel Layer
3. 防火墙是否允许 WebSocket 连接

### 3. RAG 初始化失败

**常见错误**: `__fields_set__` 错误

**原因**: Pydantic v1/v2 兼容性问题

**解决**: 确保 `backend/requirements.txt` 中依赖版本正确:
```
langchain==0.2.16
langchain-core==0.2.38
langchain-community==0.2.16
pydantic>=2.5,<3
```

### 4. 数据库连接失败

**检查**:
1. MySQL 容器是否启动: `docker ps | grep mysql`
2. 健康检查是否通过: `docker inspect chat-agent-mysql`
3. 环境变量是否正确配置

## 维护命令

### 查看日志

```bash
# 查看所有容器日志
docker-compose logs -f

# 查看特定容器日志
docker-compose logs -f backend
docker-compose logs -f web-admin
```

### 重启服务

```bash
# 重启所有服务
docker-compose restart

# 重启特定服务
docker-compose restart backend
```

### 进入容器

```bash
# 进入后端容器
docker exec -it backend bash

# 进入数据库容器
docker exec -it chat-agent-mysql mysql -uroot -p
```

### 备份数据库

```bash
docker exec chat-agent-mysql mysqldump -uroot -p${MYSQL_ROOT_PASSWORD} agent_db > backup.sql
```

### 恢复数据库

```bash
docker exec -i chat-agent-mysql mysql -uroot -p${MYSQL_ROOT_PASSWORD} agent_db < backup.sql
```

## 性能优化

### 1. Redis 缓存

系统使用 Redis 缓存频繁访问的数据，减少数据库查询。

### 2. Nginx Gzip 压缩

Nginx 已启用 Gzip 压缩，减少传输数据量。

### 3. 数据库索引

确保数据库表有适当的索引，提高查询性能。

### 4. Celery 异步任务

耗时操作（如邮件发送、数据处理）使用 Celery 异步执行，避免阻塞主线程。

## 安全建议

1. **修改默认密码**: 修改 `.env` 中的所有密码
2. **关闭 DEBUG**: 生产环境设置 `DJANGO_DEBUG=False`
3. **配置 ALLOWED_HOSTS**: 限制允许访问的域名
4. **使用 HTTPS**: 配置 SSL 证书
5. **定期备份**: 定期备份数据库和重要文件
6. **更新依赖**: 定期更新依赖包，修复安全漏洞

## 扩展功能

### 1. 工作流引擎

系统预留了工作流功能，可以自定义 AI 处理流程。

**路由**: `/workflow`

### 2. 插件系统

支持动态加载插件，扩展系统功能。

### 3. 多模型支持

可以配置多个 AI 模型，根据场景选择合适的模型。

### 4. 智能体管理

支持创建和管理多个 AI 智能体，每个智能体有独立的配置和知识库。

## 开发指南

### 本地开发

**后端**:
```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py runserver 0.0.0.0:8080
```

**前端**:
```bash
cd web-admin
npm install
npm run dev
```

### 代码结构

```
docker-mysql/
├── backend/              # Django 后端
│   ├── api/             # API 应用
│   ├── chat/            # 聊天功能
│   ├── user_management/ # 用户管理
│   ├── rag_service/     # RAG 服务
│   └── backend/         # Django 配置
├── web-admin/           # Vue 前端
│   ├── src/
│   │   ├── views/       # 页面组件
│   │   ├── router/      # 路由配置
│   │   ├── api/         # API 封装
│   │   └── layouts/     # 布局组件
│   └── nginx.conf       # Nginx 配置
├── database/            # 数据库初始化脚本
├── deploy/              # 部署配置
│   ├── docker-compose.yml
│   └── .env
└── rag/                 # RAG 向量数据
```

## 技术支持

如遇到问题，请检查:
1. Docker 容器状态: `docker ps -a`
2. 容器日志: `docker-compose logs`
3. 网络连接: `docker network inspect chat-agent-network`
4. 环境变量配置: `cat deploy/.env`

---

**版本**: 1.0.0
**更新日期**: 2025-12-30
