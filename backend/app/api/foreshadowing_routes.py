"""伏笔管理 API"""

import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.schemas import ForeshadowingCreate, ForeshadowingUpdate, ForeshadowingResolve, ForeshadowingOut
from app.models.models import Foreshadowing
from app.repository.repositories import ForeshadowingRepository
from app.rag.embedding import get_embedding

router = APIRouter(prefix="/foreshadowings", tags=["foreshadowings"])


@router.post("/", response_model=ForeshadowingOut)
async def create_foreshadowing(data: ForeshadowingCreate, db: AsyncSession = Depends(get_db)):
    repo = ForeshadowingRepository(db)
    embedding = await get_embedding(data.content)
    obj = await repo.create(
        novel_id=data.novel_id,
        content=data.content,
        planted_event_id=data.planted_event_id,
        priority=data.priority,
        embedding=embedding,
    )
    await db.commit()
    return obj


@router.get("/novel/{novel_id}/unresolved", response_model=list[ForeshadowingOut])
async def list_unresolved(novel_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    repo = ForeshadowingRepository(db)
    return await repo.get_unresolved(novel_id)


@router.put("/{foreshadowing_id}", response_model=ForeshadowingOut)
async def update_foreshadowing(foreshadowing_id: uuid.UUID, data: ForeshadowingUpdate, db: AsyncSession = Depends(get_db)):
    repo = ForeshadowingRepository(db)
    existing = await repo.session.get(Foreshadowing, foreshadowing_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Foreshadowing not found")
    embedding = None
    if data.content is not None:
        embedding = await get_embedding(data.content)
    obj = await repo.update(
        foreshadowing_id=foreshadowing_id,
        content=data.content,
        priority=data.priority,
        embedding=embedding,
    )
    await db.commit()
    return obj


@router.put("/{foreshadowing_id}/resolve", response_model=ForeshadowingOut)
async def resolve_foreshadowing(foreshadowing_id: uuid.UUID, data: ForeshadowingResolve, db: AsyncSession = Depends(get_db)):
    repo = ForeshadowingRepository(db)
    existing = await repo.session.get(Foreshadowing, foreshadowing_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Foreshadowing not found")
    embedding = await get_embedding(data.resolution_result)
    obj = await repo.resolve(
        foreshadowing_id=foreshadowing_id,
        resolved_event_id=data.resolved_event_id,
        resolution_result=data.resolution_result,
        embedding=embedding,
    )
    await db.commit()
    return obj
