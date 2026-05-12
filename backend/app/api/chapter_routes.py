"""章节管理 API"""

import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.schemas import ChapterCreate, ChapterUpdate, ChapterOut
from app.repository.repositories import ChapterRepository

router = APIRouter(prefix="/chapters", tags=["chapters"])


@router.get("/novel/{novel_id}", response_model=list[ChapterOut])
async def list_chapters(novel_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    repo = ChapterRepository(db)
    return await repo.list_by_novel(novel_id)


@router.get("/{chapter_id}", response_model=ChapterOut)
async def get_chapter(chapter_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    repo = ChapterRepository(db)
    chapter = await repo.get(chapter_id)
    if not chapter:
        raise HTTPException(status_code=404, detail="Chapter not found")
    return chapter


@router.post("/", response_model=ChapterOut)
async def create_chapter(data: ChapterCreate, db: AsyncSession = Depends(get_db)):
    repo = ChapterRepository(db)
    existing = await repo.get_by_no(data.novel_id, data.chapter_no)
    if existing:
        raise HTTPException(status_code=409, detail=f"Chapter {data.chapter_no} already exists")
    chapter = await repo.create(data.novel_id, data.chapter_no, data.title)
    if data.content:
        await repo.update_content(
            chapter_id=chapter.id,
            content=data.content,
            summary=data.summary,
            title=data.title,
            status=data.status,
        )
    await db.commit()
    await db.refresh(chapter)
    return chapter


@router.put("/{chapter_id}", response_model=ChapterOut)
async def update_chapter(chapter_id: uuid.UUID, data: ChapterUpdate, db: AsyncSession = Depends(get_db)):
    repo = ChapterRepository(db)
    chapter = await repo.get(chapter_id)
    if not chapter:
        raise HTTPException(status_code=404, detail="Chapter not found")
    await repo.update_content(
        chapter_id=chapter_id,
        content=data.content if data.content is not None else chapter.content,
        summary=data.summary if data.summary is not None else chapter.summary,
        title=data.title if data.title is not None else chapter.title,
        status=data.status if data.status is not None else chapter.status,
    )
    await db.commit()
    await db.refresh(chapter)
    return chapter
