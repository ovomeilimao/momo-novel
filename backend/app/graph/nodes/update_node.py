"""
状态更新闭环节点 — 在正文确认后自动执行：
1. 持久化章节
2. 提取事件
3. 更新角色状态
4. 管理伏笔（自动分析并更新伏笔状态）
5. 保存上下文快照

并行化设计（4 波）：
  Wave 1: summary + 角色状态 + 新角色 + 快照（并行）
  Wave 2: 持久化章节（依赖 summary）
  Wave 3: 提取事件（依赖 chapter）
  Wave 4: 伏笔更新 + 新伏笔（并行，依赖 events_data + chapter）
"""

import asyncio
import logging
import uuid
from app.graph.state import NovelState
from app.core.database import AsyncSessionLocal
from app.rag.embedding import get_embedding, get_embeddings_batch
from app.repository.repositories import (
    ChapterRepository,
    EventRepository,
    CharacterRepository,
    ForeshadowingRepository,
    ContextSnapshotRepository,
)
from app.agents.plot_agent import extract_events, generate_summary, analyze_foreshadowing_updates, extract_new_foreshadowings
from app.agents.character_agent import update_character_states, extract_new_characters

logger = logging.getLogger(__name__)


# ── 各步骤独立函数（自带 try/except） ──


async def _step1_summary(content: str) -> tuple[str, list[float] | None]:
    """生成章节摘要 + embedding"""
    try:
        summary = await generate_summary(content)
        summary_embedding = await get_embedding(summary)
        return summary, summary_embedding
    except Exception as e:
        logger.error("Step 1 (summary) 失败: %s", e, exc_info=True)
        return "", None


async def _step2_persist_chapter(
    session, novel_id, chapter_no, content, outline, summary, summary_embedding
) -> object:
    """持久化章节"""
    try:
        chapter_repo = ChapterRepository(session)

        # 从大纲中提取标题
        title = ""
        for line in outline.split("\n"):
            if "章节标题" in line:
                continue
            if line.strip().startswith("## "):
                continue
            cleaned = line.strip().strip("#").strip()
            if cleaned and len(cleaned) < 50:
                title = cleaned
                break

        chapter = await chapter_repo.get_by_no(novel_id, chapter_no)
        if not chapter:
            chapter = await chapter_repo.create(novel_id, chapter_no)

        await chapter_repo.update_content(
            chapter_id=chapter.id,
            content=content,
            summary=summary,
            title=title,
            status="APPROVED",
            summary_embedding=summary_embedding,
        )
        return chapter
    except Exception as e:
        logger.error("Step 2 (persist chapter) 失败: %s", e, exc_info=True)
        return None


async def _step3_extract_events(
    session, content, summary, novel_id, chapter
) -> list[dict] | None:
    """提取事件并持久化"""
    if not chapter:
        return None
    try:
        event_repo = EventRepository(session)
        events_data = await extract_events(content, summary)
        if events_data:
            evt_texts = [evt.get("summary", "") for evt in events_data]
            evt_embeddings = await get_embeddings_batch(evt_texts)
            for evt, evt_embedding in zip(events_data, evt_embeddings):
                await event_repo.create(
                    novel_id=novel_id,
                    chapter_id=chapter.id,
                    sequence=evt.get("sequence", 0),
                    summary=evt.get("summary", ""),
                    impact_level=evt.get("impact_level", 1),
                    embedding=evt_embedding,
                )
        return events_data
    except Exception as e:
        logger.error("Step 3 (extract events) 失败: %s", e, exc_info=True)
        return None


async def _step4_char_states(session, content, characters, chapter_no):
    """更新角色状态和身份（状态前加章节号）"""
    if not characters:
        return
    try:
        character_repo = CharacterRepository(session)
        state_updates = await update_character_states(content, characters)
        if state_updates:
            char_map = {c["name"]: c for c in characters}
            new_states = []
            matched_pairs = []
            for update in state_updates:
                char = char_map.get(update.get("name"))
                if char:
                    raw_state = update.get("new_state", "")
                    # 状态前加章节号：在37章：xxxxx
                    tagged_state = f"在{chapter_no}章：{raw_state}" if raw_state else ""
                    new_states.append(tagged_state)

                    # 检查身份是否变化
                    identity_changed = update.get("identity_changed", False)
                    new_identity = update.get("new_identity", "")
                    matched_pairs.append((
                        uuid.UUID(char["id"]),
                        tagged_state,
                        new_identity if identity_changed else None,
                    ))
            if new_states:
                state_embeddings = await get_embeddings_batch(new_states)
                for (char_id, new_state, new_identity), state_emb in zip(matched_pairs, state_embeddings):
                    if new_identity:
                        # 身份变化：调用 update 方法同时更新 base_identity 和 current_state
                        await character_repo.update(
                            character_id=char_id,
                            base_identity=new_identity,
                            current_state=new_state,
                            embedding=state_emb,
                        )
                        logger.info("角色 %s 身份更新: %s", char_id, new_identity[:50])
                    else:
                        # 仅状态变化
                        await character_repo.update_state(
                            character_id=char_id,
                            current_state=new_state,
                            chapter_no=chapter_no,
                            embedding=state_emb,
                        )
    except Exception as e:
        logger.error("Step 4 (char states) 失败: %s", e, exc_info=True)


async def _step5_new_chars(session, content, characters, novel_id, chapter_no):
    """提取并创建新角色（查库防重 + 状态加章节号）"""
    try:
        character_repo = CharacterRepository(session)
        new_chars = await extract_new_characters(content, characters)
        if not new_chars:
            return

        for char_data in new_chars:
            name = char_data.get("name", "").strip()
            if not name:
                continue

            # 查库防重：精确匹配 + 模糊匹配
            existing = await character_repo.get_by_name(novel_id, name)
            if existing:
                logger.info("角色 '%s' 已存在（精确匹配），跳过创建", name)
                continue
            existing = await character_repo.get_by_name_fuzzy(novel_id, name)
            if existing:
                logger.info("角色 '%s' 与已有角色 '%s' 模糊匹配，跳过创建", name, existing.name)
                continue

            raw_state = char_data.get("current_state", char_data.get("base_identity", ""))
            tagged_state = f"在{chapter_no}章：{raw_state}" if raw_state else ""
            emb = await get_embedding(tagged_state or raw_state)
            await character_repo.create(
                novel_id=novel_id,
                name=name,
                base_identity=char_data.get("base_identity", ""),
                current_state=tagged_state,
                embedding=emb,
            )
    except Exception as e:
        logger.error("Step 5 (new chars) 失败: %s", e, exc_info=True)


async def _step6_fs_updates(session, content, open_foreshadowings, events_data, chapter):
    """分析伏笔更新"""
    if not open_foreshadowings:
        return
    try:
        foreshadowing_repo = ForeshadowingRepository(session)
        event_repo = EventRepository(session)

        foreshadowing_updates = await analyze_foreshadowing_updates(
            chapter_content=content,
            open_foreshadowings=open_foreshadowings,
        )
        if not foreshadowing_updates:
            return

        for fs_update in foreshadowing_updates:
            fs_id = fs_update.get("foreshadowing_id")
            new_status = fs_update.get("new_status")
            if not fs_id or not new_status:
                continue
            try:
                fs_uuid = uuid.UUID(fs_id)
            except ValueError:
                continue

            if new_status == "RESOLVED":
                resolution_result = fs_update.get("resolution_result", "")
                resolution_embedding = await get_embedding(resolution_result) if resolution_result else None
                resolved_event_id = None
                if events_data and chapter:
                    chapter_events = await event_repo.list_by_chapter(chapter.id)
                    if chapter_events:
                        resolved_event_id = chapter_events[-1].id

                await foreshadowing_repo.resolve(
                    foreshadowing_id=fs_uuid,
                    resolved_event_id=resolved_event_id,
                    resolution_result=resolution_result,
                    embedding=resolution_embedding,
                )
            elif new_status == "IN_PROGRESS":
                await foreshadowing_repo.update_status(fs_uuid, "IN_PROGRESS")
    except Exception as e:
        logger.error("Step 6 (fs updates) 失败: %s", e, exc_info=True)


async def _step7_new_fs(session, novel_id, content, outline, open_foreshadowings, events_data, chapter):
    """提取并创建新伏笔"""
    try:
        foreshadowing_repo = ForeshadowingRepository(session)
        event_repo = EventRepository(session)

        existing_fs_contents = [
            {"content": f.get("content", "")} for f in open_foreshadowings
        ] if open_foreshadowings else []
        new_foreshadowings = await extract_new_foreshadowings(
            chapter_content=content,
            outline=outline,
            existing_foreshadowings=existing_fs_contents,
        )
        if not new_foreshadowings:
            return

        planted_event_id = None
        if events_data and chapter:
            chapter_events = await event_repo.list_by_chapter(chapter.id)
            if chapter_events:
                planted_event_id = chapter_events[0].id

        fs_texts = [fs.get("content", "") for fs in new_foreshadowings]
        fs_embeddings = await get_embeddings_batch(fs_texts)
        for fs_data, fs_emb in zip(new_foreshadowings, fs_embeddings):
            await foreshadowing_repo.create(
                novel_id=novel_id,
                content=fs_data["content"],
                planted_event_id=planted_event_id,
                priority=fs_data.get("priority", 3),
                embedding=fs_emb,
            )
    except Exception as e:
        logger.error("Step 7 (new fs) 失败: %s", e, exc_info=True)


async def _step8_snapshot(session, novel_id, chapter_no, context):
    """保存上下文快照"""
    try:
        snapshot_repo = ContextSnapshotRepository(session)
        await snapshot_repo.save(
            novel_id=novel_id,
            chapter_no=chapter_no,
            context=context,
        )
    except Exception as e:
        logger.error("Step 8 (snapshot) 失败: %s", e, exc_info=True)


# ── 主入口 ──


async def post_update_node(state: NovelState) -> dict:
    """
    状态更新闭环（4 波并行版）。

    Wave 1: summary + 角色状态 + 新角色 + 快照（并行）
    Wave 2: 持久化章节（依赖 summary）
    Wave 3: 提取事件（依赖 chapter）
    Wave 4: 伏笔更新 + 新伏笔（并行，依赖 events_data + chapter）
    """
    novel_id = uuid.UUID(state["novel_id"])
    chapter_no = state["chapter_no"]
    content = state["chapter_content"]
    context = state.get("context", {})
    outline = state.get("outline", "")
    characters = context.get("characters", [])
    open_foreshadowings = context.get("open_foreshadowings", [])

    try:
        async with AsyncSessionLocal() as session:
            # ── Wave 1: 并行启动独立步骤 ──
            summary_task = asyncio.create_task(_step1_summary(content))
            char_task = asyncio.create_task(_step4_char_states(session, content, characters, chapter_no))
            new_char_task = asyncio.create_task(_step5_new_chars(session, content, characters, novel_id, chapter_no))
            snapshot_task = asyncio.create_task(_step8_snapshot(session, novel_id, chapter_no, context))

            # 等待 summary 完成（关键路径）
            summary, summary_embedding = await summary_task
            logger.info("Wave 1: summary 完成 (%d 字)", len(summary))

            # ── Wave 2: 持久化章节（依赖 summary） ──
            chapter = await _step2_persist_chapter(
                session, novel_id, chapter_no, content, outline, summary, summary_embedding
            )
            logger.info("Wave 2: chapter 持久化完成")

            # ── Wave 3: 提取事件（依赖 chapter） ──
            events_data = await _step3_extract_events(session, content, summary, novel_id, chapter)
            logger.info("Wave 3: events 提取完成 (%d 个)", len(events_data) if events_data else 0)

            # ── Wave 4: 并行处理伏笔（依赖 events_data + chapter） ──
            fs_task = asyncio.create_task(
                _step6_fs_updates(session, content, open_foreshadowings, events_data, chapter)
            )
            new_fs_task = asyncio.create_task(
                _step7_new_fs(session, novel_id, content, outline, open_foreshadowings, events_data, chapter)
            )
            await asyncio.gather(fs_task, new_fs_task)
            logger.info("Wave 4: 伏笔处理完成")

            # 等待 Wave 1 的独立任务全部完成
            await asyncio.gather(char_task, new_char_task, snapshot_task)
            logger.info("所有步骤完成，提交事务")

            await session.commit()

        chapter_id = str(chapter.id) if chapter else ""
        return {
            "chapter_id": chapter_id,
            "review_status": "completed",
        }

    except Exception as e:
        logger.error("post_update_node 失败 (chapter %d): %s", chapter_no, e, exc_info=True)
        return {
            "error": f"状态更新失败: {e}",
            "review_status": "failed",
        }
