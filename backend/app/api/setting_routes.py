"""世界观设定 API"""

import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.schemas import NovelSettingCreate, NovelSettingUpdate, NovelSettingOut
from app.models.models import NovelSetting
from app.repository.repositories import SettingRepository
from app.rag.embedding import get_embedding

router = APIRouter(prefix="/settings", tags=["world-settings"])


@router.post("/", response_model=NovelSettingOut)
async def create_setting(data: NovelSettingCreate, db: AsyncSession = Depends(get_db)):
    repo = SettingRepository(db)
    embedding = await get_embedding(data.content)
    setting = await repo.create(
        novel_id=data.novel_id,
        category=data.category,
        content=data.content,
        priority=data.priority,
        embedding=embedding,
    )
    await db.commit()
    return setting


@router.get("/novel/{novel_id}", response_model=list[NovelSettingOut])
async def list_settings(novel_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    repo = SettingRepository(db)
    return await repo.list_by_novel(novel_id)


@router.put("/{setting_id}", response_model=NovelSettingOut)
async def update_setting(setting_id: uuid.UUID, data: NovelSettingUpdate, db: AsyncSession = Depends(get_db)):
    repo = SettingRepository(db)
    existing = await repo.session.get(NovelSetting, setting_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Setting not found")
    embedding = None
    if data.content is not None:
        embedding = await get_embedding(data.content)
    setting = await repo.update(
        setting_id=setting_id,
        category=data.category,
        content=data.content,
        priority=data.priority,
        embedding=embedding,
    )
    await db.commit()
    return setting
