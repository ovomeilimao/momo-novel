"""角色管理 API"""

import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.schemas import CharacterCreate, CharacterUpdate, CharacterOut
from app.models.models import Character
from app.repository.repositories import CharacterRepository
from app.rag.embedding import get_embedding

router = APIRouter(prefix="/characters", tags=["characters"])


@router.post("/", response_model=CharacterOut)
async def create_character(data: CharacterCreate, db: AsyncSession = Depends(get_db)):
    repo = CharacterRepository(db)
    # 生成初始状态 embedding
    state_text = data.current_state or data.base_identity
    embedding = await get_embedding(state_text)
    character = await repo.create(
        novel_id=data.novel_id,
        name=data.name,
        base_identity=data.base_identity,
        current_state=data.current_state,
        metadata_=data.metadata_ if data.metadata_ else {},
        embedding=embedding,
    )
    await db.commit()
    return character


@router.get("/novel/{novel_id}", response_model=list[CharacterOut])
async def list_characters(novel_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    repo = CharacterRepository(db)
    return await repo.list_by_novel(novel_id)


@router.get("/{character_id}", response_model=CharacterOut)
async def get_character(character_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    repo = CharacterRepository(db)
    char = await repo.get(character_id)
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")
    return char


@router.put("/{character_id}", response_model=CharacterOut)
async def update_character(character_id: uuid.UUID, data: CharacterUpdate, db: AsyncSession = Depends(get_db)):
    repo = CharacterRepository(db)
    existing = await repo.session.get(Character, character_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Character not found")
    embedding = None
    if data.current_state is not None or data.base_identity is not None:
        state_text = (data.current_state or existing.current_state) or (data.base_identity or existing.base_identity)
        embedding = await get_embedding(state_text)
    character = await repo.update(
        character_id=character_id,
        name=data.name,
        base_identity=data.base_identity,
        current_state=data.current_state,
        metadata_=data.metadata_,
        embedding=embedding,
    )
    await db.commit()
    return character
