"""
RAG 检索层 — 分层检索（世界观 / 角色 / 剧情 / 伏笔）然后 merge

核心原则：
1. 分开检索再 merge
2. Top-K + priority 控制上下文大小
3. 只取：最近3章 + 高 impact 事件 + 未回收伏笔
"""

import uuid
from dataclasses import dataclass, field
from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.embedding import get_embedding
from app.agents.novel_architect import format_blueprint_for_context
from app.repository.repositories import (
    SettingRepository,
    CharacterRepository,
    ChapterRepository,
    EventRepository,
    ForeshadowingRepository,
    FactRepository,
)


@dataclass
class NovelContext:
    """统一的上下文 Context 供后续 Agent 使用"""
    # 世界观设定
    world_settings: list[dict] = field(default_factory=list)
    # 角色信息
    characters: list[dict] = field(default_factory=list)
    # 最近章节
    recent_chapters: list[dict] = field(default_factory=list)
    # 重要事件
    key_events: list[dict] = field(default_factory=list)
    # 未回收伏笔
    open_foreshadowings: list[dict] = field(default_factory=list)
    # 数值事实
    facts: list[dict] = field(default_factory=list)
    # 蓝图文本（注入 planner 上下文用）
    blueprint_text: str = ""
    # 当前章节号
    current_chapter_no: int = 0

    def to_dict(self) -> dict:
        return {
            "world_settings": self.world_settings,
            "characters": self.characters,
            "recent_chapters": self.recent_chapters,
            "key_events": self.key_events,
            "open_foreshadowings": self.open_foreshadowings,
            "facts": self.facts,
            "blueprint_text": self.blueprint_text,
            "current_chapter_no": self.current_chapter_no,
        }

    def to_prompt_text(self) -> str:
        """格式化为可直接注入 prompt 的文本"""
        parts = []

        if self.world_settings:
            parts.append("【世界观设定】")
            for s in self.world_settings:
                parts.append(f"  [{s['category']}] {s['content']}")

        if self.characters:
            parts.append("\n【角色信息】")
            for c in self.characters:
                parts.append(f"  - {c['name']}：{c['current_state']}")

        if self.recent_chapters:
            # 最近 3 章提供全文，更早的章节只提供摘要
            full_chapters = self.recent_chapters[-3:]  # 按 chapter_no 升序，取最后 3 章
            summary_chapters = self.recent_chapters[:-3] if len(self.recent_chapters) > 3 else []

            if summary_chapters:
                parts.append("\n【更早章节摘要】")
                for ch in summary_chapters:
                    parts.append(f"  第{ch['chapter_no']}章 {ch['title']}：{ch['summary']}")

            parts.append("\n【近期章节全文】")
            for ch in full_chapters:
                parts.append(f"\n--- 第{ch['chapter_no']}章 {ch['title']} ---")
                parts.append(ch['content'])

        if self.key_events:
            parts.append("\n【重要事件】")
            for e in self.key_events:
                parts.append(f"  - [影响力{e['impact_level']}] {e['summary']}")

        if self.open_foreshadowings:
            parts.append("\n【未回收伏笔】")
            for f in self.open_foreshadowings:
                parts.append(f"  - [优先级{f['priority']}] {f['content']}")

        if self.facts:
            parts.append("\n【数值事实】")
            for f in self.facts:
                parts.append(f"  - [{f['category']}] {f['item']}：{f['value']}（第{f['source_chapter']}章）")

        if self.blueprint_text:
            parts.append(f"\n{self.blueprint_text}")

        return "\n".join(parts)


class ContextRetriever:
    """分层 RAG 检索器 — 混合评分（向量相似度 + 业务权重）"""

    ALPHA = 0.7  # 向量相似度权重
    BETA = 0.3   # 业务权重（priority / impact_level）

    def __init__(self, session: AsyncSession):
        self.session = session
        self.setting_repo = SettingRepository(session)
        self.character_repo = CharacterRepository(session)
        self.chapter_repo = ChapterRepository(session)
        self.event_repo = EventRepository(session)
        self.foreshadowing_repo = ForeshadowingRepository(session)

    @staticmethod
    def _hybrid_rank(scored_items: list[tuple], weight_attr: str, alpha: float, beta: float, top_k: int) -> list:
        """
        混合评分排序：
        score = α * cosine_similarity + β * normalized_weight
        cosine_similarity = 1 - cosine_distance
        normalized_weight = weight / max_weight (归一化到 0~1)
        """
        if not scored_items:
            return []
        max_weight = max(getattr(item, weight_attr) for item, _ in scored_items) or 1
        ranked = []
        for entity, distance in scored_items:
            similarity = 1.0 - distance
            normalized = getattr(entity, weight_attr) / max_weight
            score = alpha * similarity + beta * normalized
            ranked.append((entity, score))
        ranked.sort(key=lambda x: x[1], reverse=True)
        return [entity for entity, _ in ranked[:top_k]]

    async def retrieve(
        self,
        novel_id: uuid.UUID,
        chapter_no: int,
        query: str = "",
    ) -> NovelContext:
        """
        分层检索上下文（混合评分版）：
        1. 世界观设定 — 向量相似度 × priority 混合排序
        2. 角色 — 向量检索相关角色
        3. 最近 3 章 + 向量召回相关历史章节
        4. 事件 — 向量相似度 × impact_level 混合排序
        5. 伏笔 — 向量相似度 × priority 混合排序
        6. 数值事实 — 最近 15 章的去重事实
        """
        ctx = NovelContext(current_chapter_no=chapter_no)

        query_embedding = None
        if query:
            query_embedding = await get_embedding(query)

        # 1. 世界观设定 — 混合评分
        if query_embedding:
            setting_scores = await self.setting_repo.search_with_score(novel_id, query_embedding, top_k=15)
            settings = self._hybrid_rank(setting_scores, "priority", self.ALPHA, self.BETA, top_k=10)
        else:
            settings = await self.setting_repo.list_by_novel(novel_id)
            settings = settings[:10]
        ctx.world_settings = [
            {"category": s.category, "content": s.content, "priority": s.priority}
            for s in settings
        ]

        # 2. 角色信息 — 纯向量检索（角色无业务权重字段）
        if query_embedding:
            char_scores = await self.character_repo.search_with_score(novel_id, query_embedding, top_k=8)
            characters = [c for c, _ in char_scores]
        else:
            characters = await self.character_repo.list_by_novel(novel_id)
        ctx.characters = [
            {
                "id": str(c.id),
                "name": c.name,
                "base_identity": c.base_identity,
                "current_state": c.current_state or c.base_identity,
                "last_updated_chapter": c.last_updated_chapter,
            }
            for c in characters
        ]

        # 3. 最近 5 章（保底） + 向量召回相关历史章节
        recent = await self.chapter_repo.get_recent(novel_id, count=5)
        recent_ids = {ch.id for ch in recent}
        if query_embedding:
            chapter_scores = await self.chapter_repo.search_with_score(novel_id, query_embedding, top_k=5)
            for ch, _ in chapter_scores:
                if ch.id not in recent_ids:
                    recent.append(ch)
                    recent_ids.add(ch.id)
        recent.sort(key=lambda ch: ch.chapter_no)
        ctx.recent_chapters = [
            {
                "chapter_no": ch.chapter_no,
                "title": ch.title,
                "summary": ch.summary,
                "content": ch.content or "",
            }
            for ch in recent
        ]

        # 4. 事件 — 混合评分（向量相似度 × impact_level）
        if query_embedding:
            event_scores = await self.event_repo.search_with_score(novel_id, query_embedding, top_k=15)
            events = self._hybrid_rank(event_scores, "impact_level", 0.6, 0.4, top_k=10)
        else:
            events = await self.event_repo.get_high_impact(novel_id, min_level=3, top_k=10)
        ctx.key_events = [
            {"summary": e.summary, "impact_level": e.impact_level}
            for e in events
        ]

        # 5. 伏笔 — 混合评分（向量相似度 × priority）
        if query_embedding:
            fs_scores = await self.foreshadowing_repo.search_with_score(novel_id, query_embedding, top_k=15)
            foreshadowings = self._hybrid_rank(fs_scores, "priority", self.ALPHA, self.BETA, top_k=8)
        else:
            foreshadowings = await self.foreshadowing_repo.get_unresolved(novel_id)
        ctx.open_foreshadowings = [
            {"id": str(f.id), "content": f.content, "status": f.status, "priority": f.priority}
            for f in foreshadowings
        ]

        # 6. 数值事实 — 最近 15 章的去重事实
        fact_repo = FactRepository(self.session)
        facts = await fact_repo.get_latest_by_novel(novel_id, max_chapter=chapter_no)
        # 只保留最近 15 章范围内的事实
        min_chapter = max(1, chapter_no - 14)
        ctx.facts = [
            {"category": f.category, "item": f.item, "value": f.value, "source_chapter": f.source_chapter}
            for f in facts
            if f.source_chapter >= min_chapter
        ]

        # 7. 小说蓝图（如有） — 注入 planner 上下文
        from sqlalchemy import select, desc
        from app.models.models import NovelBlueprint
        bp_stmt = (
            select(NovelBlueprint)
            .where(NovelBlueprint.novel_id == novel_id)
            .order_by(desc(NovelBlueprint.version))
            .limit(1)
        )
        bp_result = await self.session.execute(bp_stmt)
        bp = bp_result.scalar_one_or_none()
        if bp and bp.blueprint:
            ctx.blueprint_text = format_blueprint_for_context(bp.blueprint, current_chapter=chapter_no)

        return ctx
