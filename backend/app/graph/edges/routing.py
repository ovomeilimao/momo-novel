"""流程控制边 — 定义节点间的转移条件"""

import logging
from app.graph.state import NovelState

logger = logging.getLogger(__name__)


def after_outline_review(state: NovelState) -> str:
    """大纲审核后的路由"""
    status = state.get("review_status", "pending")
    if status == "approved":
        return "writer"
    # pending 状态由 interrupt 处理，不会走到这里
    return "human_review_outline"


def after_content_review(state: NovelState) -> str:
    """正文审核后的路由"""
    status = state.get("review_status", "pending")
    if status == "approved":
        return "post_update"
    return "human_review_content"
