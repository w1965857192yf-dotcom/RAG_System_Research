# 领域特定的可追溯 RAG 学习系统研究

这是一个面向 PDF 学习资料的可追溯 RAG 系统。用户上传领域文档后，系统会解析 PDF、切分文本块、生成向量并写入向量数据库；提问时，系统围绕当前会话绑定的文档检索证据，生成带来源的回答，并支持查看引用页的 PDF 原文。

## 功能概览

- PDF 文档上传、解析、重新解析和删除
- 按页提取文本，保留页码、页标签和 chunk 元数据
- 文本块向量化入库，支持 Qdrant 向量检索
- 当前文档范围内的 RAG 问答，避免跨文档证据混用
- SSE 流式回答，前端实时显示生成内容
- 检索详情展示：策略、阈值、候选命中、有效证据、最高相似度和耗时
- 可追溯引用展示：文档名、页码、相似度和证据片段
- PDF 原文查看：定位引用页、缩放、全屏和证据切换
- 会话管理：新建、搜索、重命名、置顶、删除、清空历史
- 多轮追问处理：问题类型规划、会话记忆选择和问题改写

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
│   │   ├── api/                 # FastAPI 路由、依赖和错误处理
│   │   ├── application/         # 文档、会话、流式问答用例
│   │   ├── core/                # 配置、日志和通用错误
│   │   ├── domain/              # 领域规则、端口和数据类型
│   │   ├── infrastructure/      # 数据库、PDF、模型、检索、Qdrant 适配
│   │   ├── schemas/             # API 请求和响应模型
│   │   └── serializers/         # 响应数据组装
│   ├── data/                    # 本地 SQLite、上传 PDF 和运行数据
│   ├── scripts/                 # 本地状态重置脚本
│   └── tests/                   # 后端测试
├── frontend/
│   ├── src/
│   │   ├── app/                 # 工作区控制器
│   │   ├── components/          # 通用 UI 组件
│   │   ├── features/            # chat、documents、preview、sessions
│   │   ├── lib/                 # API 客户端和工具函数
│   │   ├── store/               # 前端状态
│   │   └── types/               # API 类型定义
│   └── package.json
├── docs/
│   └── thesis_outline.md        # 毕业论文大纲
├── pyproject.toml
└── uv.lock
```

## 环境准备

推荐安装：

- Python 3.11+
- Node.js 18+
- uv
- Docker，若需要本地运行 Qdrant

启动 Qdrant：

```powershell
docker run -p 6333:6333 -v qdrant_storage:/qdrant/storage qdrant/qdrant
```

后端会读取仓库根目录下的 `.env`。可按需配置：

```env
OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=
CHAT_MODEL=gpt-5.4-nano
EMBEDDING_MODEL=text-embedding-3-small
LOCAL_EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5
QDRANT_URL=http://127.0.0.1:6333
QDRANT_API_KEY=
DATABASE_URL=sqlite:///./backend/data/app.db
CORS_ORIGINS=http://localhost:5173
```

说明：

- 未配置 `OPENAI_API_KEY` 时，聊天模型不可用，系统会使用降级回答。
- 本地嵌入模型只有在模型已缓存到本机时才会加载；否则会尝试 OpenAI Embedding，再退回确定性向量。
- 未配置 `QDRANT_URL` 时，文档仍可保存和解析，但无法完成可用的向量检索。

前端可在 `frontend/.env` 配置 API 地址：

```env
VITE_API_BASE_URL=http://127.0.0.1:8000/api
```

## 安装依赖

后端：

```powershell
uv sync --extra dev
```

如果不使用 uv：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

前端：

```powershell
cd frontend
npm install
```

## 本地运行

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
- 后端文档：http://127.0.0.1:8000/docs

## 使用流程

1. 打开前端页面。
2. 进入“文档中心”，上传一份文本型 PDF。
3. 等待系统完成解析和向量入库。
4. 将文档设为当前会话文档。
5. 在聊天窗口围绕文档提问。
6. 展开回答中的“检索详情”，查看检索策略和证据。
7. 点击“查看原文”，定位到引用页继续阅读。

## 测试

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

## 关键配置项

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `CHAT_MODEL` | `gpt-5.4-nano` | 聊天回答模型 |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | OpenAI 文本嵌入模型 |
| `LOCAL_EMBEDDING_MODEL` | `BAAI/bge-small-zh-v1.5` | 本地嵌入模型名称 |
| `QDRANT_URL` | 空 | Qdrant 服务地址 |
| `QDRANT_COLLECTION_NAME` | `traceable_rag_chunks` | Qdrant 集合名 |
| `TOP_K` | `3` | 检索候选数量 |
| `REFERENCE_LIMIT` | `3` | 前端展示证据数量上限 |
| `RETRIEVAL_MIN_SCORE` | `0.35` | 有效证据相似度阈值 |
| `CHUNK_SIZE` | `600` | 文本块长度 |
| `CHUNK_OVERLAP` | `100` | 文本块重叠长度 |


