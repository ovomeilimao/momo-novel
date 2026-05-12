from pydantic import BaseModel, Field
from typing import Optional
from uuid import UUID
from datetime import datetime


# ── Novel ──

class NovelCreate(BaseModel):
    title: str
    description: str = ""
    genre: str = ""
    style_guide: str = ""


class NovelOut(BaseModel):
    id: UUID
    title: str
    description: str
    genre: str
    style_guide: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ── NovelSetting ──

class NovelSettingCreate(BaseModel):
    novel_id: UUID
    category: str
    content: str
    priority: int = 0


class NovelSettingUpdate(BaseModel):
    category: Optional[str] = None
    content: Optional[str] = None
    priority: Optional[int] = None


class NovelSettingOut(BaseModel):
    id: UUID
    novel_id: UUID
    category: str
    content: str
    priority: int
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Character ──

class CharacterCreate(BaseModel):
    novel_id: UUID
    name: str
    base_identity: str
    current_state: str = ""
    metadata_: dict = Field(default_factory=dict, alias="metadata")


class CharacterUpdate(BaseModel):
    name: Optional[str] = None
    base_identity: Optional[str] = None
    current_state: Optional[str] = None
    metadata_: Optional[dict] = Field(default=None, alias="metadata")


class CharacterOut(BaseModel):
    id: UUID
    novel_id: UUID
    name: str
    base_identity: str
    current_state: str
    last_updated_chapter: int
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Chapter ──

class ChapterCreate(BaseModel):
    novel_id: UUID
    chapter_no: int
    title: str = ""
    content: str = ""
    summary: str = ""
    status: str = "DRAFT"


class ChapterUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    summary: Optional[str] = None
    status: Optional[str] = None


class ChapterOut(BaseModel):
    id: UUID
    novel_id: UUID
    chapter_no: int
    title: str
    summary: str
    content: str
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ── Event ──

class EventCreate(BaseModel):
    novel_id: UUID
    chapter_id: UUID
    sequence: int = 0
    summary: str
    impact_level: int = 0


class EventOut(BaseModel):
    id: UUID
    novel_id: UUID
    chapter_id: UUID
    sequence: int
    summary: str
    impact_level: int
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Foreshadowing ──

class ForeshadowingCreate(BaseModel):
    novel_id: UUID
    content: str
    planted_event_id: Optional[UUID] = None
    priority: int = 0


class ForeshadowingUpdate(BaseModel):
    content: Optional[str] = None
    priority: Optional[int] = None


class ForeshadowingResolve(BaseModel):
    resolved_event_id: UUID
    resolution_result: str


class ForeshadowingOut(BaseModel):
    id: UUID
    novel_id: UUID
    content: str
    status: str
    resolution_result: str
    priority: int
    planted_event_id: Optional[UUID]
    resolved_event_id: Optional[UUID]
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Human Review ──

class ReviewRequest(BaseModel):
    """人工校验请求"""
    approved: bool
    modified_content: Optional[str] = None  # 用户修改后的内容


# ── Generation Request ──

class GenerateChapterRequest(BaseModel):
    """发起章节生成请求"""
    novel_id: UUID
    chapter_no: int
    user_instruction: str = ""  # 用户对本章的额外指示


# ── NovelFact ──

class NovelFactCreate(BaseModel):
    novel_id: UUID
    category: str
    item: str
    value: str
    source_chapter: int = 1


class NovelFactUpdate(BaseModel):
    category: Optional[str] = None
    item: Optional[str] = None
    value: Optional[str] = None
    source_chapter: Optional[int] = None


class NovelFactOut(BaseModel):
    id: UUID
    novel_id: UUID
    category: str
    item: str
    value: str
    source_chapter: int
    created_at: datetime

    model_config = {"from_attributes": True}
