import uuid
from typing import Optional
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    Novel, NovelSetting, Character, Chapter, Event, Foreshadowing, NovelFact, ContextSnapshot,
)


class NovelRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, title: str, description: str = "", genre: str = "", style_guide: str = "") -> Novel:
        novel = Novel(title=title, description=description, genre=genre, style_guide=style_guide)
        self.session.add(novel)
        await self.session.flush()
        return novel

    async def get(self, novel_id: uuid.UUID) -> Optional[Novel]:
        return await self.session.get(Novel, novel_id)

    async def list_all(self) -> list[Novel]:
        result = await self.session.execute(select(Novel).order_by(desc(Novel.created_at)))
        return list(result.scalars().all())


class SettingRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, novel_id: uuid.UUID, category: str, content: str, priority: int = 0, embedding=None) -> NovelSetting:
        obj = NovelSetting(novel_id=novel_id, category=category, content=content, priority=priority, embedding=embedding)
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def list_by_novel(self, novel_id: uuid.UUID) -> list[NovelSetting]:
        result = await self.session.execute(
            select(NovelSetting).where(NovelSetting.novel_id == novel_id).order_by(desc(NovelSetting.priority))
        )
        return list(result.scalars().all())

    async def search_by_embedding(self, novel_id: uuid.UUID, query_embedding: list[float], top_k: int = 5) -> list[NovelSetting]:
        result = await self.session.execute(
            select(NovelSetting)
            .where(NovelSetting.novel_id == novel_id)
            .where(NovelSetting.embedding.isnot(None))
            .order_by(NovelSetting.embedding.cosine_distance(query_embedding))
            .limit(top_k)
        )
        return list(result.scalars().all())

    async def search_with_score(self, novel_id: uuid.UUID, query_embedding: list[float], top_k: int = 10) -> list[tuple[NovelSetting, float]]:
        distance = NovelSetting.embedding.cosine_distance(query_embedding).label("distance")
        result = await self.session.execute(
            select(NovelSetting, distance)
            .where(NovelSetting.novel_id == novel_id)
            .where(NovelSetting.embedding.isnot(None))
            .order_by(distance)
            .limit(top_k)
        )
        return [(row[0], row[1]) for row in result.all()]

    async def update(self, setting_id: uuid.UUID, category: str = None, content: str = None, priority: int = None, embedding=None) -> Optional[NovelSetting]:
        obj = await self.session.get(NovelSetting, setting_id)
        if not obj:
            return None
        if category is not None:
            obj.category = category
        if content is not None:
            obj.content = content
        if priority is not None:
            obj.priority = priority
        if embedding is not None:
            obj.embedding = embedding
        await self.session.flush()
        return obj


class CharacterRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, novel_id: uuid.UUID, name: str, base_identity: str, current_state: str = "", metadata_: dict = None, embedding=None) -> Character:
        obj = Character(
            novel_id=novel_id, name=name, base_identity=base_identity,
            current_state=current_state or base_identity,
            metadata_=metadata_ or {}, state_embedding=embedding,
        )
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def get(self, character_id: uuid.UUID) -> Optional[Character]:
        return await self.session.get(Character, character_id)

    async def get_by_name(self, novel_id: uuid.UUID, name: str) -> Optional[Character]:
        """按小说ID + 角色名精确查询"""
        result = await self.session.execute(
            select(Character).where(
                Character.novel_id == novel_id,
                Character.name == name,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_name_fuzzy(self, novel_id: uuid.UUID, name: str) -> Optional[Character]:
        """模糊匹配：名字互相包含且长度>=2的角色视为同一人"""
        if len(name) < 2:
            return None
        all_chars = await self.list_by_novel(novel_id)
        for c in all_chars:
            if len(c.name) < 2:
                continue
            # 双向包含匹配
            if name in c.name or c.name in name:
                return c
        return None

    async def list_by_novel(self, novel_id: uuid.UUID) -> list[Character]:
        result = await self.session.execute(
            select(Character).where(Character.novel_id == novel_id)
        )
        return list(result.scalars().all())

    async def search_by_embedding(self, novel_id: uuid.UUID, query_embedding: list[float], top_k: int = 5) -> list[Character]:
        result = await self.session.execute(
            select(Character)
            .where(Character.novel_id == novel_id)
            .where(Character.state_embedding.isnot(None))
            .order_by(Character.state_embedding.cosine_distance(query_embedding))
            .limit(top_k)
        )
        return list(result.scalars().all())

    async def search_with_score(self, novel_id: uuid.UUID, query_embedding: list[float], top_k: int = 10) -> list[tuple[Character, float]]:
        distance = Character.state_embedding.cosine_distance(query_embedding).label("distance")
        result = await self.session.execute(
            select(Character, distance)
            .where(Character.novel_id == novel_id)
            .where(Character.state_embedding.isnot(None))
            .order_by(distance)
            .limit(top_k)
        )
        return [(row[0], row[1]) for row in result.all()]

    async def update_state(self, character_id: uuid.UUID, current_state: str, chapter_no: int, embedding=None):
        char = await self.get(character_id)
        if char:
            char.current_state = current_state
            char.last_updated_chapter = chapter_no
            if embedding is not None:
                char.state_embedding = embedding
            await self.session.flush()
        return char

    async def update(self, character_id: uuid.UUID, name: str = None, base_identity: str = None, current_state: str = None, metadata_: dict = None, embedding=None) -> Optional[Character]:
        char = await self.get(character_id)
        if not char:
            return None
        if name is not None:
            char.name = name
        if base_identity is not None:
            char.base_identity = base_identity
        if current_state is not None:
            char.current_state = current_state
        if metadata_ is not None:
            char.metadata_ = metadata_
        if embedding is not None:
            char.state_embedding = embedding
        await self.session.flush()
        return char


class ChapterRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, novel_id: uuid.UUID, chapter_no: int, title: str = "") -> Chapter:
        obj = Chapter(novel_id=novel_id, chapter_no=chapter_no, title=title)
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def get(self, chapter_id: uuid.UUID) -> Optional[Chapter]:
        return await self.session.get(Chapter, chapter_id)

    async def get_by_no(self, novel_id: uuid.UUID, chapter_no: int) -> Optional[Chapter]:
        result = await self.session.execute(
            select(Chapter)
            .where(Chapter.novel_id == novel_id, Chapter.chapter_no == chapter_no)
        )
        return result.scalar_one_or_none()

    async def get_recent(self, novel_id: uuid.UUID, count: int = 3) -> list[Chapter]:
        result = await self.session.execute(
            select(Chapter)
            .where(Chapter.novel_id == novel_id, Chapter.status == "APPROVED")
            .order_by(desc(Chapter.chapter_no))
            .limit(count)
        )
        chapters = list(result.scalars().all())
        chapters.reverse()
        return chapters

    async def update_content(self, chapter_id: uuid.UUID, content: str, summary: str = "", title: str = "", status: str = "DRAFT", summary_embedding=None):
        chapter = await self.get(chapter_id)
        if chapter:
            chapter.content = content
            if summary:
                chapter.summary = summary
            if title:
                chapter.title = title
            chapter.status = status
            if summary_embedding is not None:
                chapter.summary_embedding = summary_embedding
            await self.session.flush()
        return chapter

    async def list_by_novel(self, novel_id: uuid.UUID) -> list[Chapter]:
        result = await self.session.execute(
            select(Chapter)
            .where(Chapter.novel_id == novel_id)
            .order_by(Chapter.chapter_no)
        )
        return list(result.scalars().all())

    async def search_by_embedding(self, novel_id: uuid.UUID, query_embedding: list[float], top_k: int = 5) -> list[Chapter]:
        result = await self.session.execute(
            select(Chapter)
            .where(Chapter.novel_id == novel_id)
            .where(Chapter.summary_embedding.isnot(None))
            .order_by(Chapter.summary_embedding.cosine_distance(query_embedding))
            .limit(top_k)
        )
        return list(result.scalars().all())

    async def search_with_score(self, novel_id: uuid.UUID, query_embedding: list[float], top_k: int = 10) -> list[tuple[Chapter, float]]:
        distance = Chapter.summary_embedding.cosine_distance(query_embedding).label("distance")
        result = await self.session.execute(
            select(Chapter, distance)
            .where(Chapter.novel_id == novel_id)
            .where(Chapter.summary_embedding.isnot(None))
            .order_by(distance)
            .limit(top_k)
        )
        return [(row[0], row[1]) for row in result.all()]


class EventRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, novel_id: uuid.UUID, chapter_id: uuid.UUID, sequence: int, summary: str, impact_level: int = 0, embedding=None) -> Event:
        obj = Event(
            novel_id=novel_id, chapter_id=chapter_id, sequence=sequence,
            summary=summary, impact_level=impact_level, embedding=embedding,
        )
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def list_by_chapter(self, chapter_id: uuid.UUID) -> list[Event]:
        result = await self.session.execute(
            select(Event).where(Event.chapter_id == chapter_id).order_by(Event.sequence)
        )
        return list(result.scalars().all())

    async def get_high_impact(self, novel_id: uuid.UUID, min_level: int = 3, top_k: int = 10) -> list[Event]:
        result = await self.session.execute(
            select(Event)
            .where(Event.novel_id == novel_id, Event.impact_level >= min_level)
            .order_by(desc(Event.impact_level))
            .limit(top_k)
        )
        return list(result.scalars().all())

    async def search_by_embedding(self, novel_id: uuid.UUID, query_embedding: list[float], top_k: int = 5) -> list[Event]:
        result = await self.session.execute(
            select(Event)
            .where(Event.novel_id == novel_id)
            .where(Event.embedding.isnot(None))
            .order_by(Event.embedding.cosine_distance(query_embedding))
            .limit(top_k)
        )
        return list(result.scalars().all())

    async def search_with_score(self, novel_id: uuid.UUID, query_embedding: list[float], top_k: int = 10) -> list[tuple[Event, float]]:
        distance = Event.embedding.cosine_distance(query_embedding).label("distance")
        result = await self.session.execute(
            select(Event, distance)
            .where(Event.novel_id == novel_id)
            .where(Event.embedding.isnot(None))
            .order_by(distance)
            .limit(top_k)
        )
        return [(row[0], row[1]) for row in result.all()]


class ForeshadowingRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, novel_id: uuid.UUID, content: str, planted_event_id: uuid.UUID = None, priority: int = 0, embedding=None) -> Foreshadowing:
        obj = Foreshadowing(
            novel_id=novel_id, content=content, planted_event_id=planted_event_id,
            priority=priority, embedding=embedding,
        )
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def get_unresolved(self, novel_id: uuid.UUID) -> list[Foreshadowing]:
        result = await self.session.execute(
            select(Foreshadowing)
            .where(Foreshadowing.novel_id == novel_id, Foreshadowing.status != "RESOLVED")
            .order_by(desc(Foreshadowing.priority))
        )
        return list(result.scalars().all())

    async def resolve(self, foreshadowing_id: uuid.UUID, resolved_event_id: uuid.UUID, resolution_result: str, embedding=None):
        obj = await self.session.get(Foreshadowing, foreshadowing_id)
        if obj:
            obj.status = "RESOLVED"
            obj.resolved_event_id = resolved_event_id
            obj.resolution_result = resolution_result
            if embedding is not None:
                obj.embedding = embedding
            await self.session.flush()
        return obj

    async def update(self, foreshadowing_id: uuid.UUID, content: str = None, priority: int = None, embedding=None) -> Optional[Foreshadowing]:
        obj = await self.session.get(Foreshadowing, foreshadowing_id)
        if not obj:
            return None
        if content is not None:
            obj.content = content
        if priority is not None:
            obj.priority = priority
        if embedding is not None:
            obj.embedding = embedding
        await self.session.flush()
        return obj

    async def update_status(self, foreshadowing_id: uuid.UUID, status: str):
        obj = await self.session.get(Foreshadowing, foreshadowing_id)
        if obj:
            obj.status = status
            await self.session.flush()
        return obj

    async def search_by_embedding(self, novel_id: uuid.UUID, query_embedding: list[float], top_k: int = 5) -> list[Foreshadowing]:
        result = await self.session.execute(
            select(Foreshadowing)
            .where(Foreshadowing.novel_id == novel_id)
            .where(Foreshadowing.embedding.isnot(None))
            .order_by(Foreshadowing.embedding.cosine_distance(query_embedding))
            .limit(top_k)
        )
        return list(result.scalars().all())

    async def search_with_score(self, novel_id: uuid.UUID, query_embedding: list[float], top_k: int = 10) -> list[tuple[Foreshadowing, float]]:
        distance = Foreshadowing.embedding.cosine_distance(query_embedding).label("distance")
        result = await self.session.execute(
            select(Foreshadowing, distance)
            .where(Foreshadowing.novel_id == novel_id)
            .where(Foreshadowing.embedding.isnot(None))
            .order_by(distance)
            .limit(top_k)
        )
        return [(row[0], row[1]) for row in result.all()]


class FactRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, novel_id: uuid.UUID, category: str, item: str, value: str, source_chapter: int) -> NovelFact:
        obj = NovelFact(
            novel_id=novel_id, category=category, item=item,
            value=value, source_chapter=source_chapter,
        )
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def list_by_novel(self, novel_id: uuid.UUID) -> list[NovelFact]:
        result = await self.session.execute(
            select(NovelFact)
            .where(NovelFact.novel_id == novel_id)
            .order_by(NovelFact.category, NovelFact.item)
        )
        return list(result.scalars().all())

    async def get_latest_by_novel(self, novel_id: uuid.UUID, max_chapter: int = 999999) -> list[NovelFact]:
        """每个 item 只取最新一条（source_chapter 最大的）"""
        from sqlalchemy import func, and_
        # 子查询：每个 item 的最大 source_chapter
        subq = (
            select(
                NovelFact.item,
                func.max(NovelFact.source_chapter).label("max_chapter"),
            )
            .where(
                NovelFact.novel_id == novel_id,
                NovelFact.source_chapter <= max_chapter,
            )
            .group_by(NovelFact.item)
            .subquery()
        )
        result = await self.session.execute(
            select(NovelFact)
            .join(
                subq,
                and_(
                    NovelFact.item == subq.c.item,
                    NovelFact.source_chapter == subq.c.max_chapter,
                ),
            )
            .where(NovelFact.novel_id == novel_id)
            .order_by(NovelFact.category, NovelFact.item)
        )
        return list(result.scalars().all())

    async def update(self, fact_id: uuid.UUID, category: str = None, item: str = None, value: str = None, source_chapter: int = None) -> Optional[NovelFact]:
        obj = await self.session.get(NovelFact, fact_id)
        if not obj:
            return None
        if category is not None:
            obj.category = category
        if item is not None:
            obj.item = item
        if value is not None:
            obj.value = value
        if source_chapter is not None:
            obj.source_chapter = source_chapter
        await self.session.flush()
        return obj

    async def delete(self, fact_id: uuid.UUID) -> bool:
        obj = await self.session.get(NovelFact, fact_id)
        if not obj:
            return False
        await self.session.delete(obj)
        await self.session.flush()
        return True


class ContextSnapshotRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def save(self, novel_id: uuid.UUID, chapter_no: int, context: dict) -> ContextSnapshot:
        obj = ContextSnapshot(novel_id=novel_id, chapter_no=chapter_no, context=context)
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def get_by_chapter(self, novel_id: uuid.UUID, chapter_no: int) -> Optional[ContextSnapshot]:
        result = await self.session.execute(
            select(ContextSnapshot)
            .where(ContextSnapshot.novel_id == novel_id, ContextSnapshot.chapter_no == chapter_no)
        )
        return result.scalar_one_or_none()
