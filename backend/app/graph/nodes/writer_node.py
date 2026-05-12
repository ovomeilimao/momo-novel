"""正文生成节点 — 使用 WritingSkill 去 AI 味写作"""

import logging
from app.graph.state import NovelState
from app.skills import skill_loader

logger = logging.getLogger(__name__)


def _get_recent_chapter_content(state: NovelState) -> str | None:
    """从 context 中提取近期章节正文（用于跨章检测）"""
    raw_ctx = state.get("context", {})
    recent_chapters = raw_ctx.get("recent_chapters", [])
    if not recent_chapters:
        return None

    # 合并最近 2 章的正文用于跨章重复检测
    contents = []
    for ch in recent_chapters[-2:]:
        c = ch.get("content", "")
        if c:
            contents.append(c)

    return "\n".join(contents) if contents else None


async def writer_node(state: NovelState) -> dict:
    """
    正文生成阶段：
    使用 WritingSkill 基于 outline 生成章节正文（带去 AI 味处理）。
    如果 chapter_content 已由流式端点填充，则跳过 LLM 调用。

    新增：生成后执行零 LLM 成本的后写校验。
    """
    # 如果正文已由流式端点生成，跳过
    if state.get("chapter_content") and state.get("review_type") == "content":
        logger.info("writer skipped — content already set by streaming endpoint")
        # 仍然执行后写校验
        return await _validate_content(state, state["chapter_content"])

    skill = skill_loader.get("writing")
    if not skill:
        raise RuntimeError("WritingSkill 未加载，无法生成正文")

    # 构建 skill 期望的 context 格式
    raw_ctx = state.get("context", {})
    skill_context = {
        "characters": raw_ctx.get("characters", []),
        "recent_chapters": raw_ctx.get("recent_chapters", []),
        "foreshadowings": raw_ctx.get("open_foreshadowings", []),
        "world_settings": raw_ctx.get("world_settings", []),
        "key_events": raw_ctx.get("key_events", []),
        "facts": raw_ctx.get("facts", []),
    }

    chapter_no = state["chapter_no"]
    outline = state["outline"]
    user_instruction = state.get("user_instruction", "")
    novel_id = state.get("novel_id")

    logger.info("WritingSkill 开始生成第 %d 章正文, 小说: %s", chapter_no, novel_id)

    result = await skill.execute(
        operation="write_content",
        chapter_no=chapter_no,
        context=skill_context,
        outline=outline,
        user_instruction=user_instruction,
        novel_id=novel_id,
    )

    if not result.get("success"):
        raise RuntimeError(f"正文生成失败: {result.get('error', '未知错误')}")

    chapter_content = result["result"]["content"]
    ai_score = result["result"].get("ai_smell_score", 0)
    logger.info("第 %d 章正文生成完成，AI 味评分: %d", chapter_no, ai_score)

    # 执行后写校验（传入 content，不直接修改 state）
    return await _validate_content(state, chapter_content)


async def _validate_content(state: NovelState, chapter_content: str) -> dict:
    """执行 LLM 后写校验 + 跨章重复检测"""
    from app.validators.llm_validator import LLMValidator
    from app.validators.cross_chapter_validator import detect_cross_chapter_repetition

    chapter_no = state.get("chapter_no", 0)
    if not chapter_content:
        return {}

    # LLM 校验 + 修复（单次调用）
    validator = LLMValidator()
    llm_result = await validator.validate_and_fix(
        content=chapter_content,
        chapter_no=chapter_no,
        outline=state.get("outline", ""),
    )
    logger.info("第 %d 章 LLM 校验完成: passed=%s, errors=%d, warnings=%d, summary=%s",
                chapter_no, llm_result.passed, llm_result.error_count,
                llm_result.warning_count, llm_result.summary)

    # 跨章重复检测（regex，无 LLM 成本）
    recent_content = _get_recent_chapter_content(state)
    if recent_content:
        cross_issues = detect_cross_chapter_repetition(
            llm_result.fixed_content, recent_content
        )
        from app.validators.llm_validator import LLMValidationViolation
        for v in cross_issues:
            llm_result.violations.append(LLMValidationViolation(
                rule=v.rule,
                severity=v.severity,
                description=v.description,
                suggestion=v.suggestion,
            ))

    validation_dict = llm_result.to_dict()

    return {
        "chapter_content": chapter_content,
        "original_content": chapter_content,
        "fixed_content": llm_result.fixed_content,
        "validation_report": validation_dict,
        "llm_validation_report": validation_dict,
        "review_status": "pending",
        "review_type": "content",
    }
