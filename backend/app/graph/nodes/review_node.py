"""人工校验节点（使用 LangGraph interrupt）"""

import logging
from app.graph.state import NovelState

logger = logging.getLogger(__name__)


async def human_review_node(state: NovelState) -> dict:
    """
    人工校验节点 — 由 LangGraph interrupt 机制暂停。

    此节点仅负责准备校验状态。实际的暂停通过 graph 上的
    interrupt_before 配置实现。

    当用户通过 API 提交审核结果后，graph.update_state() 更新 state，
    工作流继续。
    """
    # 如果 review_status 已被流式端点或 resume_after_review 设为 approved，不要覆盖
    if state.get("review_status") == "approved":
        logger.info("review already approved, skipping")
        return {}
    logger.info("review node: status=pending, review_type=%s", state.get("review_type"))
    return {
        "review_status": "pending",
    }
