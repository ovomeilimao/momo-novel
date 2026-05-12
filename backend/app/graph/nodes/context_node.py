"""上下文检索节点"""

import uuid
import time
import logging
from app.graph.state import NovelState
from app.core.database import AsyncSessionLocal
from app.rag.retriever import ContextRetriever
from app.repository.repositories import NovelRepository, ChapterRepository

logger = logging.getLogger(__name__)


async def context_retrieval_node(state: NovelState) -> dict:
    """
    上下文检索阶段：
    - 检索最近3章
    - 检索未回收伏笔
    - 检索世界观设定
    - 检索相关角色

    RAG 查询词使用最近一章摘要（向后看），而非用户指示（向前看）。
    用户指示只传给 planner 和 writer，不参与向量检索。
    """
    novel_id = uuid.UUID(state["novel_id"])
    chapter_no = state["chapter_no"]

    t0 = time.perf_counter()
    logger.info("context_retrieval started for novel=%s chapter=%d", novel_id, chapter_no)

    async with AsyncSessionLocal() as session:
        # 获取小说信息
        novel_repo = NovelRepository(session)
        novel = await novel_repo.get(novel_id)
        style_guide = novel.style_guide if novel else ""

        t1 = time.perf_counter()
        logger.info("novel info fetched in %.2fs", t1 - t0)

        # 用最近一章的摘要作为 RAG 查询词（向后看：故事现在在哪）
        chapter_repo = ChapterRepository(session)
        recent = await chapter_repo.get_recent(novel_id, count=1)
        rag_query = recent[0].summary if recent and recent[0].summary else ""

        # 分层 RAG 检索
        retriever = ContextRetriever(session)
        ctx = await retriever.retrieve(
            novel_id=novel_id,
            chapter_no=chapter_no,
            query=rag_query,
        )

        t2 = time.perf_counter()
        logger.info("RAG retrieval completed in %.2fs", t2 - t1)

    logger.info("context_retrieval total: %.2fs", time.perf_counter() - t0)

    return {
        "context": ctx.to_dict(),
        "context_text": ctx.to_prompt_text(),
        "style_guide": style_guide,
    }
