# 领域特定的可追溯 RAG 学习系统研究

面向 PDF 学习资料的可追溯 RAG 系统。系统支持上传文本型 PDF、按页解析并切分文本、生成向量写入 Qdrant；用户提问时，后端会在当前会话绑定的文档范围内检索证据，生成流式回答，并在前端展示引用页、相似度、证据片段和 PDF 原文预览。

> 当前项目聚焦文本型 PDF。扫描件或图片型 PDF 没有可抽取文本时会被标记为解析失败。

## 功能概览

- PDF 文档上传、重命名、解析、强制重新解析和删除。
- 按页保存 PDF 文本，保留页码、页标签、chunk 编号、字符偏移和文档元数据。
- 文本块向量化入库，基于 Qdrant 做当前文档内的 dense retrieval。
- SSE 流式问答，前端逐字显示回答并支持停止生成。
- 引用溯源：展示文档名、页码、相似度、证据片段和引用页 PDF 原文。
- 检索追踪：记录检索策略、阈值、候选命中数、过滤命中数、最高分、耗时和 grounded 状态。
- 会话管理：新建、搜索、重命名、置顶、删除、清空历史和绑定当前文档。
- 多轮追问：基于问题规划、会话记忆选择和问题改写处理上下文相关问题。
- 直接回答分流：寒暄、系统操作、用户偏好、文档元信息和超出范围问题可跳过检索。

## 技术栈

后端：

- Python 3.11+
- FastAPI + Uvicorn
- SQLAlchemy + SQLite
- PyMuPDF
- Qdrant Client
- LangChain OpenAI / LlamaIndex OpenAI Embedding
- Sentence Transformers
- Pytest

前端：

- React 18
- TypeScript
- Vite
- React Query
- Zustand
- Tailwind CSS
- pdfjs-dist
- Vitest

## 项目结构

```text
.
├── backend/
│   ├── app/
│   │   ├── api/                 # FastAPI 路由、依赖、SSE 和错误处理
│   │   ├── application/         # 文档、会话、流式问答用例
│   │   ├── core/                # 配置、日志和通用错误
│   │   ├── domain/              # 领域规则、端口和数据类型
│   │   ├── infrastructure/      # 数据库、PDF、模型、检索、Qdrant 适配
│   │   ├── schemas/             # API 请求和响应模型
│   │   └── serializers/         # 响应数据组装
│   ├── data/                    # 本地 SQLite、上传 PDF、manifest 等运行数据
│   ├── scripts/                 # 本地维护脚本
│   └── tests/                   # 后端测试
├── frontend/
│   ├── src/
│   │   ├── app/                 # 工作区控制器
│   │   ├── components/          # 通用 UI 组件
│   │   ├── features/            # chat、documents、preview、sessions
│   │   ├── lib/                 # API 客户端和工具函数
│   │   ├── store/               # 前端状态
│   │   └── types/               # API 类型定义
│   ├── .env.example
│   └── package.json
├── pyproject.toml
├── uv.lock
└── README.md
```

## 快速开始

### 1. 准备环境

推荐安装：

- Python 3.11+
- Node.js 18+
- uv
- Docker，用于本地运行 Qdrant

启动 Qdrant：

```powershell
docker run -p 6333:6333 -v qdrant_storage:/qdrant/storage qdrant/qdrant
```

### 2. 配置后端环境变量

后端默认配置选型在 `backend/app/core/config.py`。如果需要覆盖默认值，可以在仓库根目录添加 `.env`，后端启动时会自动读取：

```env
OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=
CHAT_MODEL=gpt-5.4-nano
EMBEDDING_MODEL=text-embedding-3-small
LOCAL_EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5
QDRANT_URL=http://127.0.0.1:6333
QDRANT_API_KEY=
QDRANT_COLLECTION_NAME=traceable_rag_chunks
DATABASE_URL=sqlite:///./backend/data/app.db
CORS_ORIGINS=http://localhost:5173
TOP_K=3
REFERENCE_LIMIT=3
RETRIEVAL_MIN_SCORE=0.35
CHUNK_SIZE=600
CHUNK_OVERLAP=100
```

说明：

- `OPENAI_API_KEY` 为空时，聊天模型不可用；系统仍会保存会话，并使用内置降级回答。
- 嵌入优先使用已缓存到本机的 `LOCAL_EMBEDDING_MODEL`；未命中本地模型时尝试 OpenAI Embedding；仍不可用时使用确定性向量，便于本地开发和测试。
- `QDRANT_URL` 为空或 Qdrant 不可用时，文档可以上传和解析，但无法完成可用的向量检索。
- `OPENAI_BASE_URL` 可填写 OpenAI 兼容服务地址；为空时使用依赖库默认地址。

### 3. 配置前端环境变量

可复制 `frontend/.env.example` 为 `frontend/.env`：

```env
VITE_API_BASE_URL=http://127.0.0.1:8000/api
```

### 4. 安装依赖

后端：

```powershell
uv sync --extra dev
```

前端：

```powershell
cd frontend
npm install
```

### 5. 本地运行

启动后端：

```powershell
uv run uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

启动前端：

```powershell
cd frontend
npm run dev
```

默认访问地址：

- 前端：http://localhost:5173
- 后端 API：http://127.0.0.1:8000/api
- Swagger 文档：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/api/health

## 使用流程

1. 打开前端页面。
2. 进入文档中心，上传一份文本型 PDF。
3. 等待系统完成解析、切块、嵌入和向量入库。
4. 将文档设为当前会话文档。
5. 在聊天窗口围绕文档提问。
6. 展开回答中的检索详情，查看检索策略和证据命中情况。
7. 点击引用或查看原文，定位到 PDF 引用页继续阅读。

## API 摘要

所有接口默认带 `/api` 前缀。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/health` | 健康检查 |
| `GET` | `/sessions` | 获取会话列表，支持 `search` 查询 |
| `POST` | `/sessions` | 新建会话 |
| `GET` | `/sessions/{session_id}` | 获取会话详情和消息 |
| `PATCH` | `/sessions/{session_id}` | 更新标题、置顶状态或绑定文档 |
| `DELETE` | `/sessions/{session_id}` | 删除单个会话 |
| `DELETE` | `/sessions` | 清空会话 |
| `POST` | `/chat/stream` | SSE 流式问答 |
| `GET` | `/documents` | 获取文档列表 |
| `POST` | `/documents/upload` | 上传 PDF |
| `GET` | `/documents/{document_id}` | 获取文档详情 |
| `PATCH` | `/documents/{document_id}` | 更新文档展示名 |
| `POST` | `/documents/{document_id}/ingest` | 解析或重新解析文档 |
| `GET` | `/documents/{document_id}/preview?page_number=1` | 获取指定页文本预览 |
| `GET` | `/documents/{document_id}/content` | 获取 PDF 原文件 |
| `DELETE` | `/documents/{document_id}` | 删除文档和缓存数据 |

## 关键配置项

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `APP_NAME` | `Traceable RAG System` | FastAPI 应用名称 |
| `APP_ENV` | `development` | 运行环境标识 |
| `API_PREFIX` | `/api` | API 路由前缀 |
| `DATABASE_URL` | `sqlite:///./backend/data/app.db` | SQLite 数据库地址 |
| `CORS_ORIGINS` | `http://localhost:5173` | 允许访问后端的前端源，多个值用逗号分隔 |
| `OPENAI_API_KEY` | 空 | OpenAI 或兼容服务 API Key |
| `OPENAI_BASE_URL` | 空 | OpenAI 兼容服务地址 |
| `CHAT_MODEL` | `gpt-5.4-nano` | 聊天回答模型，也兼容 `OPENAI_CHAT_MODEL` |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | OpenAI 文本嵌入模型，也兼容 `OPENAI_EMBEDDING_MODEL` |
| `LOCAL_EMBEDDING_MODEL` | `BAAI/bge-small-zh-v1.5` | 本地嵌入模型名称 |
| `QDRANT_URL` | 空 | Qdrant 服务地址 |
| `QDRANT_API_KEY` | 空 | Qdrant API Key |
| `QDRANT_COLLECTION_NAME` | `traceable_rag_chunks` | Qdrant 集合名 |
| `QDRANT_TIMEOUT_SECONDS` | `30` | Qdrant 请求超时时间 |
| `TOP_K` | `3` | 向量检索候选数量 |
| `REFERENCE_LIMIT` | `3` | 最终展示引用数量上限 |
| `RETRIEVAL_MIN_SCORE` | `0.35` | 有效证据相似度阈值 |
| `CHUNK_SIZE` | `600` | 文本块长度 |
| `CHUNK_OVERLAP` | `100` | 文本块重叠长度 |
| `SOURCE_DOCS_DIR` | `backend/data/source_docs` | 上传 PDF 存储目录 |
| `MANIFEST_DIR` | `backend/data/manifests` | 文档解析 manifest 输出目录 |

## 常用命令

后端测试：

```powershell
uv run pytest
```

前端测试：

```powershell
cd frontend
npm test
```

前端构建检查：

```powershell
cd frontend
npm run build
```

代码风格检查：

```powershell
uv run ruff check .
```

## 数据与缓存

- SQLite 数据库默认写入 `backend/data/app.db`。
- 上传的 PDF 默认写入 `backend/data/source_docs/`。
- 文档解析摘要默认写入 `backend/data/manifests/`。
- 以上运行数据已在 `.gitignore` 中忽略，适合作为本地研究和调试状态。
