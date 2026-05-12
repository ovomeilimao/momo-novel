"""
AI Novel Workspace — FastAPI 入口点

该文件是 FastAPI 应用的主入口，负责初始化应用、配置中间件、
注册 API 路由以及管理应用的生命周期事件。
"""

# 导入标准库
import os
import logging
from contextlib import asynccontextmanager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)

logger = logging.getLogger(__name__)

# 导入第三方库
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# 从当前文件所在的目录加载 .env 文件中的环境变量
# 这使得应用配置（如数据库连接字符串、API 密钥等）可以与代码分离
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

# 导入应用核心模块
from app.core.database import engine  # 数据库引擎
from app.models.models import Base      # SQLAlchemy 的声明性基类

# 导入各个模块的 API 路由
from app.api.novel_routes import router as novel_router
from app.api.character_routes import router as character_router
from app.api.setting_routes import router as setting_router
from app.api.chapter_routes import router as chapter_router
from app.api.foreshadowing_routes import router as foreshadowing_router
from app.api.generation_routes import router as generation_router
from app.api.import_routes import router as import_router
from app.api.fact_routes import router as fact_router
from app.api.crawler import router as crawler_router
from app.api.bqg128_routes import router as bqg128_router
from app.api.bqg840_routes import router as bqg840_router
from app.api.architect_routes import router as architect_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI 应用的生命周期管理器。

    在应用启动时执行初始化操作，在应用关闭时执行清理操作。
    这对于数据库连接、模型加载等任务非常有用。

    Args:
        app (FastAPI): FastAPI 应用实例。
    """
    # --- 应用启动时执行 ---
    logger.info("正在启动应用...")
    async with engine.begin() as conn:
        # 对于开发环境，自动创建数据库表。
        # 注意：在生产环境中，推荐使用 Alembic 进行数据库迁移管理。
        logger.info("正在初始化数据库...")
        
        # 检查并创建 pgvector 扩展，用于向量相似度搜索
        await conn.execute(
            __import__("sqlalchemy").text("CREATE EXTENSION IF NOT EXISTS vector")
        )
        
        # 根据 app.models.models 中定义的模型创建所有表
        await conn.run_sync(Base.metadata.create_all)
        logger.info("数据库初始化完成。")

    yield  # 在此暂停，等待应用运行

    # --- 应用关闭时执行 ---
    logger.info("正在关闭应用...")
    # 关闭 embedding 客户端
    from app.rag.embedding import close_client
    await close_client()
    # 优雅地关闭数据库连接池
    await engine.dispose()
    logger.info("应用已关闭。")


# 初始化 FastAPI 应用实例
app = FastAPI(
    title="AI Novel Workspace",
    description="一个基于 LangGraph 多 Agent 工作流的小说自动编排系统",
    version="0.1.0",
    lifespan=lifespan,  # 注册生命周期管理器
)

# 配置 CORS (跨源资源共享) 中间件
# 这允许来自任何源的 Web 前端访问此 API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],      # 允许所有来源
    allow_credentials=True,   # 允许携带凭证 (如 cookies)
    allow_methods=["*"],      # 允许所有 HTTP 方法 (GET, POST, etc.)
    allow_headers=["*"],      # 允许所有 HTTP 请求头
)

# 注册 API 路由
# 将不同模块的路由添加到主应用中，并统一添加 /api 前缀
logger.info("正在注册 API 路由...")
app.include_router(novel_router, prefix="/api", tags=["Novels"])
app.include_router(character_router, prefix="/api", tags=["Characters"])
app.include_router(setting_router, prefix="/api", tags=["Settings"])
app.include_router(chapter_router, prefix="/api", tags=["Chapters"])
app.include_router(foreshadowing_router, prefix="/api", tags=["Foreshadowing"])
app.include_router(generation_router, prefix="/api", tags=["Generation"])
app.include_router(import_router, prefix="/api", tags=["Import"])
app.include_router(fact_router, prefix="/api", tags=["Facts"])
app.include_router(crawler_router, prefix="/api", tags=["Crawler"])
app.include_router(bqg128_router, prefix="/api", tags=["bqg128"])
app.include_router(bqg840_router, prefix="/api", tags=["bqg840"])
app.include_router(architect_router, prefix="/api", tags=["Architect"])
logger.info("API 路由注册完成。")

@app.get("/", tags=["Root"])
async def root():
    """
    根路由，提供应用的基本信息和文档链接。
    
    Returns:
        dict: 包含应用名称、版本和文档路径的字典。
    """
    return {
        "name": "AI Novel Workspace",
        "version": "0.1.0",
        "docs_url": "/docs",  # API 交互式文档 (Swagger UI)
        "redoc_url": "/redoc" # 备选 API 文档
    }

# 如果直接运行此文件 (例如 uvicorn main:app)，则会启动服务器
if __name__ == "__main__":
    import uvicorn
    logger.info("启动 Uvicorn 服务器...")
    uvicorn.run(app, host="0.0.0.0", port=8000)
