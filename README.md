# Momo Novel Backend

基于 **FastAPI + LangGraph + RAG** 的 AI 小说自动创作后端系统。通过多 Agent 协作工作流，实现从小说规划、大纲生成、正文创作到状态追踪的全自动化流程。

## 技术栈

| 类别 | 技术 |
|------|------|
| Web 框架 | FastAPI + Uvicorn |
| AI 编排 | LangChain + LangGraph |
| 数据库 | PostgreSQL + pgvector（向量检索） |
| ORM | SQLAlchemy 2.0（异步） |
| 数据库迁移 | Alembic |
| Embedding | Qwen / OpenAI 兼容接口 |
| LLM 支持 | DeepSeek / OpenAI / Gemini / Claude |

## 项目结构

```
backend/
├── main.py                    # FastAPI 应用入口
├── pyproject.toml             # Python 项目配置
├── requirements.txt           # 依赖清单
├── alembic.ini                # 数据库迁移配置
├── .env                       # 环境变量（需自行创建）
│
├── app/
│   ├── api/                   # API 路由层
│   │   ├── novel_routes.py        # 小说管理接口
│   │   ├── character_routes.py    # 角色管理接口
│   │   ├── chapter_routes.py      # 章节管理接口
│   │   ├── setting_routes.py      # 世界观设定接口
│   │   ├── foreshadowing_routes.py # 伏笔管理接口
│   │   ├── fact_routes.py         # 数值事实接口
│   │   ├── generation_routes.py   # 小说生成接口（核心）
│   │   ├── architect_routes.py    # 小说架构设计接口
│   │   └── import_routes.py       # 小说导入接口
│   │
│   ├── agents/                # AI Agent 实现
│   │   ├── novel_architect.py     # 小说架构师（生成总纲）
│   │   ├── planner.py             # 剧情规划 Agent
│   │   ├── writer.py              # 正文写作 Agent
│   │   ├── character_agent.py     # 角色状态追踪 Agent
│   │   └── plot_agent.py          # 剧情分析 Agent
│   │
│   ├── graph/                 # LangGraph 工作流
│   │   ├── state.py               # 全局状态定义
│   │   ├── runner.py              # 工作流构建与执行
│   │   ├── nodes/                 # 工作流节点
│   │   │   ├── context_node.py        # 上下文检索（RAG）
│   │   │   ├── planner_node.py        # 大纲规划
│   │   │   ├── writer_node.py         # 正文生成
│   │   │   ├── audit_node.py          # 连续性审计
│   │   │   ├── review_node.py         # 人工审核
│   │   │   └── update_node.py         # 状态更新闭环
│   │   └── edges/
│   │       └── routing.py             # 条件路由逻辑
│   │
│   ├── rag/                   # RAG 检索增强
│   │   ├── retriever.py           # 分层检索器（混合评分）
│   │   └── embedding.py           # Embedding 服务封装
│   │
│   ├── repository/            # 数据访问层
│   │   └── repositories.py        # 各模型的 Repository
│   │
│   ├── models/                # 数据库模型
│   │   └── models.py              # SQLAlchemy 模型定义
│   │
│   ├── schemas/               # Pydantic 数据模式
│   │   └── schemas.py             # 请求/响应 Schema
│   │
│   ├── core/                  # 核心配置
│   │   ├── config.py              # 应用配置管理
│   │   ├── database.py            # 数据库连接
│   │   └── llm.py                 # LLM 客户端工厂
│   │
│   ├── validators/            # 校验器
│   │   ├── continuity_auditor.py  # 连续性审计（LLM）
│   │   ├── cross_chapter_validator.py # 跨章重复检测
│   │   ├── llm_validator.py       # LLM 内容校验
│   │   ├── outline_validator.py   # 大纲校验
│   │   └── post_write_validator.py # 写后校验
│   │
│   ├── skills/                # 技能系统
│   │   ├── base.py                # 基础技能类
│   │   ├── loader.py              # 技能加载器
│   │   └── writing/
│   │       ├── handler.py         # 写作技能（去AI味）
│   │       ├── prompt.md          # 写作提示词
│   │       ├── schema.json        # 输出格式定义
│   │       └── examples/          # 示例数据
│   │           └── ai_smell_examples.json
│   │
│   ├── etl/                   # 数据处理
│   │   ├── import_service.py      # 小说导入服务
│   │   ├── novel_parser.py        # 小说解析器
│   │   ├── chapter_analyzer.py    # 章节分析
│   │   └── embedding_service.py   # 嵌入服务
│   │
│   └── utils/                 # 工具函数
│       └── json_parser.py         # LLM JSON 解析
│
├── alembic/                   # 数据库迁移脚本
└── scripts/                   # 辅助脚本
```

## 核心架构

### LangGraph 工作流

系统使用 LangGraph 构建多节点工作流，实现章节生成的全自动化：

```
START
  │
  ▼
┌─────────────────┐
│ Context Retrieval│ ← RAG 检索相关上下文（角色/事件/伏笔/设定）
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│     Planner     │ ← 基于上下文生成章节大纲
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Human Review   │ ← 人工审核大纲（可修改/批准/拒绝）
│    (Outline)    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│     Writer      │ ← 生成章节正文（去AI味处理）
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Continuity Audit│ ← 连续性审计（LLM校验 + 跨章检测）
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Human Review   │ ← 人工审核正文（可修改/批准/选择版本）
│   (Content)     │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Post Update    │ ← 状态更新闭环
└────────┬────────┘
         │
         ▼
       END
```

### Post Update 状态更新闭环

章节确认后自动执行 4 波并行更新：

```
Wave 1（并行）:
  ├─ 生成章节摘要 + Embedding
  ├─ 更新已有角色状态（含身份变化检测）
  ├─ 提取并创建新角色（查库防重）
  └─ 保存上下文快照

Wave 2（依赖 Wave 1）:
  └─ 持久化章节数据

Wave 3（依赖 Wave 2）:
  └─ 提取关键事件

Wave 4（并行，依赖 Wave 3）:
  ├─ 分析伏笔更新（解决/推进）
  └─ 提取并创建新伏笔
```

### RAG 分层检索

使用混合评分（向量相似度 × 业务权重）进行上下文检索：

| 检索层 | 评分方式 | Top-K |
|--------|----------|-------|
| 世界观设定 | α × cosine + β × priority | 10 |
| 角色信息 | 纯向量相似度 | 8 |
| 近期章节 | 最近5章 + 向量召回 | 动态 |
| 关键事件 | α × cosine + β × impact_level | 10 |
| 未回收伏笔 | α × cosine + β × priority | 8 |
| 数值事实 | 最近15章去重 | 动态 |

## 数据库模型

### 核心实体

| 模型 | 说明 | 关键字段 |
|------|------|----------|
| `Novel` | 小说 | title, description, genre, style_guide |
| `Chapter` | 章节 | chapter_no, title, content, summary, status |
| `Character` | 角色 | name, base_identity, current_state, state_embedding |
| `NovelSetting` | 世界观设定 | category, content, priority, embedding |
| `Event` | 关键事件 | summary, impact_level, embedding |
| `Foreshadowing` | 伏笔 | content, status, priority, embedding |
| `NovelFact` | 数值事实 | category, item, value, source_chapter |
| `ContextSnapshot` | 上下文快照 | chapter_no, context (JSONB) |
| `NovelBlueprint` | 小说蓝图 | blueprint (JSONB), version |
| `ArchitectConversation` | 架构师对话 | role, content |

### 角色状态管理

角色有两类核心字段：

- **`base_identity`**：角色的核心设定（如"城主府少主"），通常不改变，仅在身份揭示/转变时更新
- **`current_state`**：角色的当前状态（如"在第37章：与妖兽激战后重伤"），每章自动更新

状态格式：`"在{章节号}章：{状态描述}"`

## API 接口

所有接口以 `/api` 为前缀。

### 小说管理

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/novels` | 创建小说 |
| GET | `/api/novels` | 列出所有小说 |
| GET | `/api/novels/{id}` | 获取小说详情 |
| DELETE | `/api/novels/{id}` | 删除小说 |

### 角色管理

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/novels/{id}/characters` | 创建角色 |
| GET | `/api/novels/{id}/characters` | 列出小说角色 |
| PUT | `/api/characters/{id}` | 更新角色（支持修改 base_identity） |
| DELETE | `/api/characters/{id}` | 删除角色 |

### 章节管理

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/novels/{id}/chapters` | 列出小说章节 |
| GET | `/api/chapters/{id}` | 获取章节详情 |

### 世界观设定

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/novels/{id}/settings` | 创建设定 |
| GET | `/api/novels/{id}/settings` | 列出设定 |
| PUT | `/api/settings/{id}` | 更新设定 |
| DELETE | `/api/settings/{id}` | 删除设定 |

### 伏笔管理

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/novels/{id}/foreshadowings` | 创建伏笔 |
| GET | `/api/novels/{id}/foreshadowings` | 列出伏笔 |
| PUT | `/api/foreshadowings/{id}` | 更新伏笔 |
| PUT | `/api/foreshadowings/{id}/resolve` | 解决伏笔 |

### 数值事实

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/novels/{id}/facts` | 创建事实 |
| GET | `/api/novels/{id}/facts` | 列出事实 |
| PUT | `/api/facts/{id}` | 更新事实 |
| DELETE | `/api/facts/{id}` | 删除事实 |

### 小说生成（核心）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/novels/{id}/generate` | 启动章节生成 |
| POST | `/api/generation/{thread_id}/review` | 提交审核结果 |
| POST | `/api/generation/{thread_id}/select-version` | 选择版本（原文/修复版） |
| GET | `/api/generation/{thread_id}/state` | 获取生成状态 |
| POST | `/api/novels/{id}/generate/stream` | 流式生成（SSE） |

### 小说架构师

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/novels/{id}/architect/chat` | 与架构师对话 |
| GET | `/api/novels/{id}/architect/blueprint` | 获取小说蓝图 |
| POST | `/api/novels/{id}/architect/apply` | 应用蓝图到小说 |

### 小说导入

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/import/upload` | 上传并导入小说文件 |

## 快速开始

### 环境要求

- Python 3.10+
- PostgreSQL 14+（需安装 pgvector 扩展）

### 安装依赖

```bash
# 使用 uv（推荐）
uv pip install -r requirements.txt

# 或使用 pip
pip install -r requirements.txt
```

### 配置环境变量

创建 `.env` 文件：

```env
# LLM 配置（选择一个）
LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=your_api_key
DEEPSEEK_MODEL_ID=deepseek-chat

# Embedding 配置
QWEN_API_KEY=your_qwen_api_key
QWEN_MODEL_ID=text-embedding-v3

# 数据库配置
DB_USER=postgres
DB_PASSWORD=your_password
DB_HOST=localhost
DB_PORT=5432
DB_NAME=momo_novel
```

### 启动服务

```bash
# 开发模式
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# 或直接运行
python main.py
```

### 访问文档

启动后访问：
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## 工作流示例

### 1. 创建小说并设置世界观

```bash
# 创建小说
curl -X POST http://localhost:8000/api/novels \
  -H "Content-Type: application/json" \
  -d '{"title": "我的小说", "genre": "玄幻"}'

# 添加世界观设定
curl -X POST http://localhost:8000/api/novels/{novel_id}/settings \
  -H "Content-Type: application/json" \
  -d '{"category": "修炼体系", "content": "炼气→筑基→金丹→元婴→化神", "priority": 10}'
```

### 2. 创建角色

```bash
curl -X POST http://localhost:8000/api/novels/{novel_id}/characters \
  -H "Content-Type: application/json" \
  -d '{"name": "张三", "base_identity": "普通村民，天资聪颖"}'
```

### 3. 生成章节

```bash
curl -X POST http://localhost:8000/api/novels/{novel_id}/generate \
  -H "Content-Type: application/json" \
  -d '{"chapter_no": 1, "user_instruction": "主角觉醒修炼天赋"}'
```

### 4. 审核并确认

```bash
# 审核大纲
curl -X POST http://localhost:8000/api/generation/{thread_id}/review \
  -H "Content-Type: application/json" \
  -d '{"action": "approve"}'

# 审核正文（选择修复版）
curl -X POST http://localhost:8000/api/generation/{thread_id}/select-version \
  -H "Content-Type: application/json" \
  -d '{"version": "fixed"}'
```

## LLM 配置

支持多种 LLM 提供商，在 `.env` 中通过 `LLM_PROVIDER` 切换：

| 提供商 | 配置项 | 推荐模型 |
|--------|--------|----------|
| DeepSeek | `DEEPSEEK_API_KEY` | deepseek-chat |
| OpenAI | `OPENAI_API_KEY` | gpt-4o |
| Gemini | `GEMINI_API_KEY` | gemini-2.0-flash |
| Claude | `ANTHROPIC_API_KEY` | claude-sonnet-4-20250514 |

## 设计理念

1. **RAG 驱动的上下文管理**：通过向量检索动态获取相关上下文，避免长文本截断问题
2. **多 Agent 协作**：不同 Agent 负责不同任务（规划、写作、审计、角色追踪）
3. **人工审核闭环**：关键节点支持人工干预，确保质量
4. **状态自动追踪**：章节确认后自动更新角色状态、事件、伏笔等
5. **去 AI 味处理**：WritingSkill 内置去 AI 味逻辑，提升文本自然度
