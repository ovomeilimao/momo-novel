"""连续性审计节点 — 基于 LLM 的结构化审查"""

import logging
from app.graph.state import NovelState
from app.validators.continuity_auditor import ContinuityAuditor

logger = logging.getLogger(__name__)

# 配置开关：是否启用连续性审计
# 可通过环境变量或配置文件控制
ENABLE_CONTINUITY_AUDIT = True


async def continuity_audit_node(state: NovelState) -> dict:
    """
    连续性审计节点（可选，消耗 LLM token）。

    在 writer 节点之后运行，检查章节内容的连续性问题。
    如果有 critical 级别问题，会触发自动改写。
    """
    if not ENABLE_CONTINUITY_AUDIT:
        logger.info("连续性审计已禁用，跳过")
        return {}

    chapter_content = state.get("chapter_content", "")
    chapter_no = state.get("chapter_no", 0)

    if not chapter_content:
        logger.warning("章节内容为空，跳过连续性审计")
        return {}

    # 获取上下文信息
    raw_ctx = state.get("context", {})
    style_guide = state.get("style_guide", "")
    outline = state.get("outline", "")

    # 构建审计上下文
    audit_context = {
        "characters": raw_ctx.get("characters", []),
        "recent_chapters": raw_ctx.get("recent_chapters", []),
        "foreshadowings": raw_ctx.get("open_foreshadowings", []),
        "settings": raw_ctx.get("settings", []),
    }

    # 执行审计
    auditor = ContinuityAuditor()
    audit_result = await auditor.audit(
        chapter_content=chapter_content,
        chapter_no=chapter_no,
        context=audit_context,
        style_guide=style_guide,
        outline=outline,
    )

    audit_dict = audit_result.to_dict()

    if not audit_result.passed:
        logger.warning(
            "第 %d 章连续性审计未通过：评分 %d，critical %d",
            chapter_no,
            audit_result.overall_score,
            audit_result.critical_count,
        )

        # 尝试自动改写（仅一次）
        from app.skills import skill_loader
        skill = skill_loader.get("writing")
        if skill:
            try:
                # 构建改写提示，包含审计发现的问题
                issues_text = "\n".join([
                    f"- [{i.severity}] {i.category}: {i.description} → {i.suggestion}"
                    for i in audit_result.issues
                    if i.severity in ("critical", "warning")
                ])

                humanize_context = {
                    "characters": audit_context["characters"],
                    "recent_chapters": audit_context["recent_chapters"],
                    "foreshadowings": audit_context["foreshadowings"],
                }

                # 改写时附加审计问题提示
                humanize_result = await skill.execute(
                    operation="humanize",
                    content=chapter_content,
                    context=humanize_context,
                )

                if humanize_result.get("success"):
                    new_content = humanize_result["result"]["content"]

                    # 再次审计
                    new_audit = await auditor.audit(
                        chapter_content=new_content,
                        chapter_no=chapter_no,
                        context=audit_context,
                        style_guide=style_guide,
                        outline=outline,
                    )

                    # 只有第二次审计通过才使用改写后的内容
                    if new_audit.passed:
                        logger.info("自动改写成功，连续性审计通过")
                        chapter_content = new_content
                        audit_dict = new_audit.to_dict()
                    else:
                        logger.warning("自动改写后连续性审计仍未通过，保留原内容交由人工审核")
            except Exception as e:
                logger.error("自动改写失败: %s", str(e))

    elif audit_result.warning_count > 0:
        logger.info(
            "第 %d 章连续性审计通过（评分 %d），有 %d 个 warning",
            chapter_no,
            audit_result.overall_score,
            audit_result.warning_count,
        )
    else:
        logger.info(
            "第 %d 章连续性审计通过（评分 %d），无问题",
            chapter_no,
            audit_result.overall_score,
        )

    return {
        "chapter_content": chapter_content,
        "audit_report": audit_dict,
    }
