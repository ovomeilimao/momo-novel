"""编剧规划节点"""

import time
import logging
from app.graph.state import NovelState
from app.agents.planner import generate_outline
from app.validators.outline_validator import validate_outline

logger = logging.getLogger(__name__)


async def planner_node(state: NovelState) -> dict:
    """
    剧情规划阶段：
    综合 Context 生成章节大纲。
    如果 outline 已由流式端点填充，则跳过 LLM 调用。
    """
    # 如果大纲已由流式端点生成，跳过
    if state.get("outline") and state.get("review_type") == "outline":
        logger.info("planner skipped — outline already set by streaming endpoint")
        return {}

    t0 = time.perf_counter()
    logger.info("planner started for chapter=%d", state["chapter_no"])

    outline = await generate_outline(
        context_text=state["context_text"],
        chapter_no=state["chapter_no"],
        user_instruction=state.get("user_instruction", ""),
    )

    logger.info("planner completed in %.2fs, outline length=%d chars", time.perf_counter() - t0, len(outline))

    # 大纲结构校验（零 LLM 成本）
    passed, issues = validate_outline(outline)
    if not passed:
        logger.warning("大纲校验未通过: %s", issues)

    return {
        "outline": outline,
        "review_status": "pending",
        "review_type": "outline",
        "outline_validation": {"passed": passed, "issues": issues},
    }
