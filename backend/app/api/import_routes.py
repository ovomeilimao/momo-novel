"""
小说导入 API

- POST /import/novel — 从目录导入小说
- GET /import/status/{task_id} — 查询导入进度
"""

import asyncio
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from app.core.database import AsyncSessionLocal
from app.etl.import_service import ImportService, ImportProgress

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/import", tags=["import"])

# 存储导入任务状态
_import_tasks: dict[str, dict] = {}


class ImportNovelRequest(BaseModel):
    """导入小说请求"""
    novel_dir: str                  # 小说目录路径
    novel_title: str = ""           # 小说标题
    novel_description: str = ""     # 小说简介
    genre: str = "修仙"             # 小说类型
    style_guide: str = ""           # 写作风格指南


class ImportNovelResponse(BaseModel):
    """导入小说响应"""
    task_id: str
    status: str
    message: str


class ImportStatusResponse(BaseModel):
    """导入状态响应"""
    task_id: str
    status: str                     # pending, running, completed, failed
    progress: Optional[dict] = None
    result: Optional[dict] = None
    error: Optional[str] = None


@router.post("/novel", response_model=ImportNovelResponse)
async def start_import_novel(
    req: ImportNovelRequest,
    background_tasks: BackgroundTasks,
):
    """
    启动小说导入任务

    导入过程在后台执行，通过 GET /import/status/{task_id} 查询进度。
    """
    task_id = str(uuid.uuid4())

    # 初始化任务状态
    _import_tasks[task_id] = {
        "status": "pending",
        "progress": None,
        "result": None,
        "error": None,
    }

    # 启动后台任务
    background_tasks.add_task(
        _run_import_task,
        task_id=task_id,
        novel_dir=req.novel_dir,
        novel_title=req.novel_title,
        novel_description=req.novel_description,
        genre=req.genre,
        style_guide=req.style_guide,
    )

    return ImportNovelResponse(
        task_id=task_id,
        status="pending",
        message="导入任务已启动",
    )


@router.get("/status/{task_id}", response_model=ImportStatusResponse)
async def get_import_status(task_id: str):
    """查询导入任务状态"""
    task = _import_tasks.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    return ImportStatusResponse(
        task_id=task_id,
        status=task["status"],
        progress=task["progress"],
        result=task["result"],
        error=task["error"],
    )


async def _run_import_task(
    task_id: str,
    novel_dir: str,
    novel_title: str,
    novel_description: str,
    genre: str,
    style_guide: str,
):
    """执行导入任务（后台）"""
    task = _import_tasks[task_id]
    task["status"] = "running"

    def progress_callback(progress: ImportProgress):
        """更新进度"""
        task["progress"] = {
            "total_chapters": progress.total_chapters,
            "current_chapter": progress.current_chapter,
            "phase": progress.phase,
            "message": progress.message,
        }

    try:
        async with AsyncSessionLocal() as session:
            service = ImportService(session)
            result = await service.import_novel(
                novel_dir=novel_dir,
                novel_title=novel_title,
                novel_description=novel_description,
                genre=genre,
                style_guide=style_guide,
                progress_callback=progress_callback,
            )

            task["status"] = "completed"
            task["result"] = {
                "novel_id": result.novel_id,
                "novel_title": result.novel_title,
                "chapters_imported": result.chapters_imported,
                "events_created": result.events_created,
                "characters_created": result.characters_created,
                "characters_updated": result.characters_updated,
                "foreshadowings_created": result.foreshadowings_created,
                "foreshadowings_updated": result.foreshadowings_updated,
                "errors": result.errors,
            }

            if result.errors:
                logger.warning(f"导入完成但有错误: {result.errors}")

    except Exception as e:
        logger.exception(f"导入任务失败: {e}")
        task["status"] = "failed"
        task["error"] = str(e)
