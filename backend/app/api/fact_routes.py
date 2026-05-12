"""数值事实 API — 手动管理小说中的数值数据（价格、距离、年龄等）"""

import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.schemas import NovelFactCreate, NovelFactUpdate, NovelFactOut
from app.repository.repositories import FactRepository

router = APIRouter(prefix="/facts", tags=["novel-facts"])


@router.post("/", response_model=NovelFactOut)
async def create_fact(data: NovelFactCreate, db: AsyncSession = Depends(get_db)):
    repo = FactRepository(db)
    fact = await repo.create(
        novel_id=data.novel_id,
        category=data.category,
        item=data.item,
        value=data.value,
        source_chapter=data.source_chapter,
    )
    await db.commit()
    return fact


@router.get("/novel/{novel_id}", response_model=list[NovelFactOut])
async def list_facts(novel_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    repo = FactRepository(db)
    return await repo.list_by_novel(novel_id)


@router.put("/{fact_id}", response_model=NovelFactOut)
async def update_fact(fact_id: uuid.UUID, data: NovelFactUpdate, db: AsyncSession = Depends(get_db)):
    repo = FactRepository(db)
    fact = await repo.update(
        fact_id=fact_id,
        category=data.category,
        item=data.item,
        value=data.value,
        source_chapter=data.source_chapter,
    )
    if not fact:
        raise HTTPException(status_code=404, detail="Fact not found")
    await db.commit()
    return fact


@router.delete("/{fact_id}")
async def delete_fact(fact_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    repo = FactRepository(db)
    deleted = await repo.delete(fact_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Fact not found")
    await db.commit()
    return {"ok": True}
