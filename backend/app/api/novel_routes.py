"""
小说相关的 CRUD (创建、读取、更新、删除) API

该文件定义了所有与小说 (Novel) 模型相关的 API 路由。
它使用 FastAPI 的 APIRouter 来组织路由，并遵循 RESTful 设计原则。
"""

# 导入标准库
import uuid

# 导入 FastAPI 和 SQLAlchemy 相关库
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

# 导入应用内部模块
from app.core.database import get_db  # 数据库会话依赖注入
from app.schemas.schemas import NovelCreate, NovelOut  # Pydantic 数据模型
from app.repository.repositories import NovelRepository  # 数据库操作仓库

# 创建一个 APIRouter 实例
# - prefix="/novels": 所有在这个 router 中定义的路由都会自动加上 /novels 前缀。
# - tags=["novels"]: 在 API 文档 (如 Swagger UI) 中对这些路由进行分组。
router = APIRouter(prefix="/novels", tags=["novels"])


@router.post("/", response_model=NovelOut, status_code=201)
async def create_novel(data: NovelCreate, db: AsyncSession = Depends(get_db)):
    """
    创建一部新小说。

    Args:
        data (NovelCreate): 从请求体中获取的小说创建数据，经过 Pydantic 模型验证。
        db (AsyncSession): 通过依赖注入获取的数据库会话。

    Returns:
        NovelOut: 新创建的小说信息，由 Pydantic 模型格式化。
    """
    # 实例化仓库类，传入当前请求的数据库会话
    repo = NovelRepository(db)
    
    # 调用仓库方法创建新的小说记录
    novel = await repo.create(
        title=data.title,
        description=data.description,
        genre=data.genre,
        style_guide=data.style_guide,
    )
    
    # 提交数据库事务以永久保存更改
    await db.commit()
    
    # 返回新创建的小说对象
    return novel


@router.get("/", response_model=list[NovelOut])
async def list_novels(db: AsyncSession = Depends(get_db)):
    """
    获取所有小说的列表。

    Args:
        db (AsyncSession): 数据库会话。

    Returns:
        list[NovelOut]: 包含所有小说信息的列表。
    """
    repo = NovelRepository(db)
    return await repo.list_all()


@router.get("/{novel_id}", response_model=NovelOut)
async def get_novel(novel_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """
    根据 ID 获取单部小说的详细信息。

    Args:
        novel_id (uuid.UUID): 从 URL 路径中获取的小说 ID。
        db (AsyncSession): 数据库会话。

    Raises:
        HTTPException: 如果找不到对应 ID 的小说，则返回 404 错误。

    Returns:
        NovelOut: 找到的小说的详细信息。
    """
    repo = NovelRepository(db)
    novel = await repo.get(novel_id)
    
    # 如果未找到小说，则引发 HTTP 404 异常
    if not novel:
        raise HTTPException(status_code=404, detail="Novel not found")
        
    return novel
