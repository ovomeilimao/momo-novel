# 小说导入功能

## 概述

本模块提供小说导入功能，可以将已编写的小说文件导入到数据库中，自动分析章节内容、提取角色、事件和伏笔。

## 功能特性

- **小说文件解析**：支持 .txt 和 .md 格式，自动识别章节号
- **章节内容分析**：使用 LLM 分析章节，提取摘要、事件、角色、伏笔
- **向量嵌入生成**：为摘要、事件、角色、伏笔生成 embedding，支持语义搜索
- **数据库入库**：将分析结果存入 PostgreSQL 数据库

## 文件结构

```
backend/app/etl/
├── README.md              # 本文档
├── __init__.py
├── novel_parser.py        # 小说文件解析器
├── chapter_analyzer.py    # 章节内容分析 Agent
├── embedding_service.py   # Embedding 生成服务
└── import_service.py      # 导入服务（协调整个流程）
```

## 使用方法

### 1. 通过 API 导入

启动后端服务后，调用导入 API：

```bash
# 启动导入任务
curl -X POST http://localhost:8000/api/import/novel \
  -H "Content-Type: application/json" \
  -d '{
    "novel_dir": "D:\\novel\\寒途问道",
    "novel_title": "寒途问道",
    "genre": "修仙"
  }'

# 查询导入状态
curl http://localhost:8000/api/import/status/{task_id}
```

### 2. 通过脚本导入

```bash
cd backend
python scripts/import_novel.py --novel-dir "D:\novel\寒途问道" --title "寒途问道"
```

### 3. 通过前端界面导入

1. 访问 http://localhost:5173/import
2. 填写小说目录路径和其他信息
3. 点击"开始导入"按钮
4. 等待导入完成

## 小说文件格式要求

### 目录结构

```
小说目录/
├── 001.txt    # 第1章
├── 002.txt    # 第2章
├── 003.txt    # 第3章
└── ...
```

### 文件命名规则

支持以下命名格式：
- `001.txt`, `002.txt` （纯数字）
- `第1章.txt`, `第2章.txt` （中文格式）
- `chapter_1.txt`, `chapter_2.txt` （英文格式）

### 文件内容格式

建议在文件开头包含章节标题：

```txt
## 第一节 暗窟

黑暗是有重量的。

沈决靠在湿冷的岩壁上...
```

## 分析结果

导入完成后，系统会提取以下信息：

### 1. 章节信息
- 标题
- 摘要（100-200字）
- 原文内容

### 2. 关键事件
- 事件摘要
- 影响等级（0-5）

### 3. 角色信息
- 角色名称
- 身份背景
- 当前状态

### 4. 伏笔线索
- 伏笔内容
- 状态（PLANTED/IN_PROGRESS/RESOLVED）
- 优先级（0-5）

## 注意事项

1. **导入时间**：每章分析大约需要 10-30 秒，取决于章节长度和 LLM 响应速度
2. **网络依赖**：需要调用 DeepSeek API（分析）和 Qwen API（embedding）
3. **数据库空间**：每章大约占用 10-50KB 数据库空间（包括原文和向量）
4. **章节长度**：建议每章 2000-10000 字，过长可能影响分析质量
5. **空文件跳过**：自动跳过空文件和无法解析的文件

## 配置

确保 `.env` 文件中配置了以下环境变量：

```env
# DeepSeek API（用于章节分析）
DEEPSEEK_API_KEY=your_api_key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL_ID=deepseek-chat

# Qwen API（用于生成 embedding）
QWEN_API_KEY=your_api_key
QWEN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_MODEL_ID=qwen3.6-plus

# PostgreSQL 数据库
DB_USER=your_user
DB_PASSWORD=your_password
DB_HOST=your_host
DB_PORT=5432
DB_NAME=your_database
```

## 故障排查

### 问题：导入失败，提示"未找到有效的章节文件"

**原因**：目录中没有符合命名规则的文件

**解决**：
- 检查文件名是否包含数字
- 检查文件扩展名是否为 .txt 或 .md
- 检查文件是否为空

### 问题：分析结果不准确

**原因**：LLM 分析可能受到章节内容质量影响

**解决**：
- 确保章节内容完整、连贯
- 可以在章节开头添加标题
- 避免章节过长（建议 2000-10000 字）

### 问题：导入速度慢

**原因**：需要调用外部 API 生成 embedding

**解决**：
- 这是正常现象，每章需要 10-30 秒
- 可以分批导入，避免一次性导入过多章节
- 确保网络连接稳定
