"""
小说导入服务

协调整个导入流程（与生成流程保持一致）：
1. 创建小说记录
2. 逐章分析
3. 每章导入后更新角色状态
4. 每章导入后更新伏笔状态
"""

import logging
import uuid
from dataclasses import dataclass
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.repository.repositories import (
    NovelRepository,
    ChapterRepository,
    EventRepository,
    CharacterRepository,
    ForeshadowingRepository,
)
from app.etl.novel_parser import parse_novel_directory, ChapterFile
from app.etl.chapter_analyzer import analyze_chapter, ChapterAnalysis, CharacterInfo, ForeshadowingInfo
from app.etl.embedding_service import generate_embedding

logger = logging.getLogger(__name__)


@dataclass
class ImportProgress:
    """导入进度"""
    total_chapters: int           # 总章节数
    current_chapter: int          # 当前章节
    phase: str                    # 当前阶段
    message: str                  # 进度消息
    error: Optional[str] = None   # 错误信息


@dataclass
class ImportResult:
    """导入结果"""
    novel_id: str                 # 小说 ID
    novel_title: str              # 小说标题
    chapters_imported: int        # 导入章节数
    events_created: int           # 创建事件数
    characters_created: int       # 创建角色数
    characters_updated: int       # 更新角色数
    foreshadowings_created: int   # 创建伏笔数
    foreshadowings_updated: int   # 更新伏笔数
    errors: list[str]             # 错误列表


class ImportService:
    """小说导入服务"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.novel_repo = NovelRepository(session)
        self.chapter_repo = ChapterRepository(session)
        self.event_repo = EventRepository(session)
        self.character_repo = CharacterRepository(session)
        self.foreshadowing_repo = ForeshadowingRepository(session)

        # 角色缓存 {name: character_id}
        self._character_cache: dict[str, uuid.UUID] = {}
        # 伏笔缓存 {content_prefix: foreshadowing_id}
        self._foreshadowing_cache: dict[str, uuid.UUID] = {}

    async def import_novel(
        self,
        novel_dir: str,
        novel_title: str = "",
        novel_description: str = "",
        genre: str = "修仙",
        style_guide: str = "",
        progress_callback=None,
    ) -> ImportResult:
        """
        导入小说（与生成流程保持一致）

        Args:
            novel_dir: 小说目录路径
            novel_title: 小说标题（可选，默认使用目录名）
            novel_description: 小说简介
            genre: 小说类型
            style_guide: 写作风格指南
            progress_callback: 进度回调函数

        Returns:
            导入结果
        """
        errors = []
        events_created = 0
        characters_created = 0
        characters_updated = 0
        foreshadowings_created = 0
        foreshadowings_updated = 0

        # 1. 解析小说文件
        self._report_progress(progress_callback, 0, 0, "parsing", "正在解析小说文件...")

        try:
            chapters = parse_novel_directory(novel_dir)
        except Exception as e:
            return ImportResult(
                novel_id="",
                novel_title="",
                chapters_imported=0,
                events_created=0,
                characters_created=0,
                characters_updated=0,
                foreshadowings_created=0,
                foreshadowings_updated=0,
                errors=[f"解析小说文件失败: {e}"],
            )

        if not chapters:
            return ImportResult(
                novel_id="",
                novel_title="",
                chapters_imported=0,
                events_created=0,
                characters_created=0,
                characters_updated=0,
                foreshadowings_created=0,
                foreshadowings_updated=0,
                errors=["未找到有效的章节文件"],
            )

        total_chapters = len(chapters)
        logger.info(f"解析完成，共 {total_chapters} 个章节")

        # 2. 创建小说记录
        if not novel_title:
            from pathlib import Path
            novel_title = Path(novel_dir).name

        novel = await self.novel_repo.create(
            title=novel_title,
            description=novel_description,
            genre=genre,
            style_guide=style_guide,
        )
        novel_id = novel.id
        logger.info(f"创建小说: {novel_id} - {novel_title}")

        # 3. 逐章导入（与生成流程一致）
        for i, chapter_file in enumerate(chapters):
            chapter_no = chapter_file.chapter_no
            self._report_progress(
                progress_callback, total_chapters, i + 1, "analyzing",
                f"正在分析第 {chapter_no} 章..."
            )

            try:
                # 分析章节内容
                analysis = await analyze_chapter(
                    chapter_no=chapter_no,
                    content=chapter_file.content,
                    previous_context=self._get_previous_context(chapters[:i]),
                )

                # 生成摘要 embedding
                summary_embedding = await generate_embedding(analysis.summary)

                # 创建章节记录
                chapter = await self.chapter_repo.create(
                    novel_id=novel_id,
                    chapter_no=chapter_no,
                    title=analysis.title,
                )

                # 更新章节内容
                await self.chapter_repo.update_content(
                    chapter_id=chapter.id,
                    content=chapter_file.content,
                    summary=analysis.summary,
                    title=analysis.title,
                    status="APPROVED",
                    summary_embedding=summary_embedding,
                )

                # 4. 导入事件
                for seq, event_info in enumerate(analysis.events):
                    event_embedding = await generate_embedding(event_info.summary)
                    await self.event_repo.create(
                        novel_id=novel_id,
                        chapter_id=chapter.id,
                        sequence=seq + 1,
                        summary=event_info.summary,
                        impact_level=event_info.impact_level,
                        embedding=event_embedding,
                    )
                    events_created += 1

                # 5. 导入/更新角色
                for char_info in analysis.characters:
                    result = await self._import_character(
                        novel_id=novel_id,
                        chapter_no=chapter_no,
                        char_info=char_info,
                    )
                    if result == "created":
                        characters_created += 1
                    elif result == "updated":
                        characters_updated += 1

                # 6. 导入/更新伏笔
                for fs_info in analysis.foreshadowings:
                    result = await self._import_foreshadowing(
                        novel_id=novel_id,
                        chapter_no=chapter_no,
                        fs_info=fs_info,
                    )
                    if result == "created":
                        foreshadowings_created += 1
                    elif result == "updated":
                        foreshadowings_updated += 1

                # 每章提交一次
                await self.session.commit()
                logger.info(f"第 {chapter_no} 章导入完成")

            except Exception as e:
                error_msg = f"第 {chapter_no} 章导入失败: {e}"
                logger.error(error_msg)
                errors.append(error_msg)
                # 回滚当前章节
                await self.session.rollback()

        self._report_progress(
            progress_callback, total_chapters, total_chapters, "completed",
            "导入完成！"
        )

        return ImportResult(
            novel_id=str(novel_id),
            novel_title=novel_title,
            chapters_imported=total_chapters - len(errors),
            events_created=events_created,
            characters_created=characters_created,
            characters_updated=characters_updated,
            foreshadowings_created=foreshadowings_created,
            foreshadowings_updated=foreshadowings_updated,
            errors=errors,
        )

    async def _import_character(
        self,
        novel_id: uuid.UUID,
        chapter_no: int,
        char_info: CharacterInfo,
    ) -> str:
        """
        导入角色信息（支持去重和状态更新）

        Returns:
            "created" - 新创建
            "updated" - 更新已有
            "skipped" - 跳过
        """
        char_name = char_info.name.strip()
        if not char_name:
            return "skipped"

        # 检查缓存
        if char_name in self._character_cache:
            # 更新现有角色状态
            character_id = self._character_cache[char_name]
            state_embedding = await generate_embedding(char_info.current_state)
            await self.character_repo.update_state(
                character_id=character_id,
                current_state=char_info.current_state,
                chapter_no=chapter_no,
                embedding=state_embedding,
            )
            return "updated"

        # 检查数据库中是否已存在
        existing_chars = await self.character_repo.list_by_novel(novel_id)
        for char in existing_chars:
            if char.name == char_name:
                # 已存在，更新状态
                self._character_cache[char_name] = char.id
                state_embedding = await generate_embedding(char_info.current_state)
                await self.character_repo.update_state(
                    character_id=char.id,
                    current_state=char_info.current_state,
                    chapter_no=chapter_no,
                    embedding=state_embedding,
                )
                return "updated"

        # 创建新角色
        state_embedding = await generate_embedding(
            f"{char_info.identity} {char_info.current_state}"
        )
        character = await self.character_repo.create(
            novel_id=novel_id,
            name=char_name,
            base_identity=char_info.identity,
            current_state=char_info.current_state,
            embedding=state_embedding,
        )
        self._character_cache[char_name] = character.id
        return "created"

    async def _import_foreshadowing(
        self,
        novel_id: uuid.UUID,
        chapter_no: int,
        fs_info: ForeshadowingInfo,
    ) -> str:
        """
        导入伏笔信息（支持去重和状态更新）

        Returns:
            "created" - 新创建
            "updated" - 更新已有
            "skipped" - 跳过
        """
        fs_content = fs_info.content.strip()
        if not fs_content:
            return "skipped"

        # 使用内容前20个字符作为去重键
        cache_key = fs_content[:20]

        # 检查缓存
        if cache_key in self._foreshadowing_cache:
            foreshadowing_id = self._foreshadowing_cache[cache_key]
            # 更新伏笔状态
            if fs_info.status == "RESOLVED":
                await self.foreshadowing_repo.resolve(
                    foreshadowing_id=foreshadowing_id,
                    resolved_event_id=None,
                    resolution_result=fs_content,
                )
            else:
                await self.foreshadowing_repo.update_status(
                    foreshadowing_id=foreshadowing_id,
                    status=fs_info.status,
                )
            return "updated"

        # 检查数据库中是否已存在未解决的相似伏笔
        unresolved = await self.foreshadowing_repo.get_unresolved(novel_id)
        for fs in unresolved:
            if fs.content[:20] == cache_key:
                # 已存在，更新状态
                self._foreshadowing_cache[cache_key] = fs.id
                if fs_info.status == "RESOLVED":
                    await self.foreshadowing_repo.resolve(
                        foreshadowing_id=fs.id,
                        resolved_event_id=None,
                        resolution_result=fs_content,
                    )
                else:
                    await self.foreshadowing_repo.update_status(
                        foreshadowing_id=fs.id,
                        status=fs_info.status,
                    )
                return "updated"

        # 创建新伏笔
        fs_embedding = await generate_embedding(fs_content)
        foreshadowing = await self.foreshadowing_repo.create(
            novel_id=novel_id,
            content=fs_content,
            priority=fs_info.priority,
            embedding=fs_embedding,
        )
        self._foreshadowing_cache[cache_key] = foreshadowing.id
        return "created"

    def _get_previous_context(self, previous_chapters: list[ChapterFile]) -> str:
        """获取前文上下文"""
        if not previous_chapters:
            return ""

        # 只取最近 3 章的开头部分
        recent_chapters = previous_chapters[-3:]
        context_parts = []

        for ch in recent_chapters:
            # 取每章前 500 字
            preview = ch.content[:500]
            if ch.title:
                context_parts.append(f"【{ch.title}】\n{preview}")
            else:
                context_parts.append(f"【第{ch.chapter_no}章】\n{preview}")

        return "\n\n".join(context_parts)

    def _report_progress(
        self,
        callback,
        total: int,
        current: int,
        phase: str,
        message: str,
        error: str = None,
    ):
        """报告进度"""
        if callback:
            progress = ImportProgress(
                total_chapters=total,
                current_chapter=current,
                phase=phase,
                message=message,
                error=error,
            )
            callback(progress)


async def import_novel_from_directory(
    novel_dir: str,
    novel_title: str = "",
    novel_description: str = "",
    genre: str = "修仙",
    style_guide: str = "",
) -> ImportResult:
    """
    便捷函数：从目录导入小说

    Args:
        novel_dir: 小说目录路径
        novel_title: 小说标题
        novel_description: 小说简介
        genre: 小说类型
        style_guide: 写作风格指南

    Returns:
        导入结果
    """
    async with AsyncSessionLocal() as session:
        service = ImportService(session)
        return await service.import_novel(
            novel_dir=novel_dir,
            novel_title=novel_title,
            novel_description=novel_description,
            genre=genre,
            style_guide=style_guide,
        )
