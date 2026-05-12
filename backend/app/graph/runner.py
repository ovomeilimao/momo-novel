"""
LangGraph 工作流定义与执行入口

Graph 结构（v2：新增连续性审计节点）：
START → Context Retrieval → Planner → [interrupt] Human Review Outline
    → Writer → [可选] Continuity Audit → [interrupt] Human Review Content
    → Post Update → END
"""

import asyncio
import logging
import uuid as _uuid
import time

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver

_logger = logging.getLogger(__name__)

# 保存后台任务引用，防止 GC 回收未完成的 task
_background_tasks: set[asyncio.Task] = set()

from app.graph.state import NovelState
from app.graph.nodes.context_node import context_retrieval_node
from app.graph.nodes.planner_node import planner_node
from app.graph.nodes.writer_node import writer_node
from app.graph.nodes.audit_node import continuity_audit_node
from app.graph.nodes.review_node import human_review_node
from app.graph.nodes.update_node import post_update_node
from app.graph.edges.routing import after_outline_review, after_content_review


def build_graph() -> StateGraph:
    """构建小说创作工作流 StateGraph"""

    graph = StateGraph(NovelState)

    # ── 添加节点 ──
    graph.add_node("context_retrieval", context_retrieval_node)
    graph.add_node("planner", planner_node)
    graph.add_node("human_review_outline", human_review_node)
    graph.add_node("writer", writer_node)
    graph.add_node("continuity_audit", continuity_audit_node)  # 新增：连续性审计
    graph.add_node("human_review_content", human_review_node)
    graph.add_node("post_update", post_update_node)

    # ── 添加边 ──
    # START → 上下文检索
    graph.add_edge(START, "context_retrieval")

    # 上下文检索 → 编剧规划
    graph.add_edge("context_retrieval", "planner")

    # 编剧规划 → 大纲人工审核
    graph.add_edge("planner", "human_review_outline")

    # 大纲审核后 → 条件路由
    graph.add_conditional_edges(
        "human_review_outline",
        after_outline_review,
        {
            "writer": "writer",
            "human_review_outline": "human_review_outline",
        },
    )

    # 正文生成 → 连续性审计 → 正文人工审核
    graph.add_edge("writer", "continuity_audit")
    graph.add_edge("continuity_audit", "human_review_content")

    # 正文审核后 → 条件路由
    graph.add_conditional_edges(
        "human_review_content",
        after_content_review,
        {
            "post_update": "post_update",
            "human_review_content": "human_review_content",
        },
    )

    # 状态更新 → END
    graph.add_edge("post_update", END)

    return graph


# ── Checkpointer（使用内存存储，生产环境可换 PostgreSQL） ──
checkpointer = MemorySaver()

# ── 编译 Graph（关键：interrupt_before 实现人工校验暂停） ──
workflow = build_graph().compile(
    checkpointer=checkpointer,
    interrupt_before=["planner", "human_review_outline", "human_review_content"],
)


async def start_generation(
    novel_id: str,
    chapter_no: int,
    user_instruction: str = "",
    thread_id: str | None = None,
) -> dict:
    """
    启动章节生成工作流。

    工作流会在 human_review_outline 节点前暂停，
    等待用户通过 resume_after_review 提交审核结果。

    Args:
        novel_id: 小说 ID
        chapter_no: 章节号
        user_instruction: 用户指示
        thread_id: 线程 ID（用于 checkpointer）

    Returns:
        包含当前状态和线程 ID 的字典
    """
    if not thread_id:
        thread_id = str(_uuid.uuid4())

    config = {"configurable": {"thread_id": thread_id}}

    initial_state = {
        "novel_id": novel_id,
        "chapter_no": chapter_no,
        "user_instruction": user_instruction,
        "context": {},
        "context_text": "",
        "outline": "",
        "chapter_content": "",
        "chapter_id": "",
        "review_status": "pending",
        "review_type": "",
        "modified_content": None,
        "style_guide": "",
        "error": None,
        # 双版本支持
        "original_content": None,
        "fixed_content": None,
        "llm_validation_report": None,
        "selected_version": None,
    }

    # 异步执行直到第一个 interrupt
    t0 = time.perf_counter()
    _logger.info("start_generation: novel=%s chapter=%d thread=%s", novel_id, chapter_no, thread_id)

    result = None
    async for event in workflow.astream(initial_state, config):
        result = event

    _logger.info("start_generation: workflow reached interrupt in %.2fs", time.perf_counter() - t0)

    # 获取当前状态快照
    snapshot = workflow.get_state(config)

    return {
        "thread_id": thread_id,
        "status": "context_ready",
        "next_node": snapshot.next,
        "state": _extract_review_info(snapshot.values),
    }


async def resume_after_review(
    thread_id: str,
    approved: bool,
    modified_content: str | None = None,
) -> dict:
    """
    用户提交审核结果后，恢复工作流。

    对于 outline 审核：同步执行 writer 节点（较快），然后返回。
    对于 content 审核：仅更新状态，立即返回，由前端轮询驱动 post_update。

    Args:
        thread_id: 线程 ID
        approved: 是否通过
        modified_content: 修改后的内容（如果用户修改了大纲/正文）

    Returns:
        包含当前状态的字典
    """
    config = {"configurable": {"thread_id": thread_id}}

    # 获取当前状态
    snapshot = workflow.get_state(config)
    current_state = snapshot.values

    review_type = current_state.get("review_type", "")

    # ── 竞态防护 ──

    # 防护 1：幂等性 — 已 approved 则不重复执行
    if current_state.get("review_status") == "approved" and not modified_content:
        _logger.info("resume_after_review: already approved, skipping (thread=%s)", thread_id)
        return {
            "thread_id": thread_id,
            "status": "already_approved",
            "state": _extract_review_info(current_state),
        }

    # 防护 2：review_type 为空说明流式端点尚未完成
    if not review_type:
        _logger.warning("resume_after_review: review_type is empty, stream not finished (thread=%s)", thread_id)
        return {
            "thread_id": thread_id,
            "status": "error",
            "error": "流式生成尚未完成，请等待",
            "state": _extract_review_info(current_state),
        }

    # 防护 3：对应内容字段为空则拒绝
    if review_type == "outline" and not current_state.get("outline"):
        _logger.warning("resume_after_review: outline is empty (thread=%s)", thread_id)
        return {
            "thread_id": thread_id,
            "status": "error",
            "error": "大纲内容为空，请等待流式生成完成",
            "state": _extract_review_info(current_state),
        }
    if review_type == "content" and not current_state.get("chapter_content"):
        _logger.warning("resume_after_review: chapter_content is empty (thread=%s)", thread_id)
        return {
            "thread_id": thread_id,
            "status": "error",
            "error": "正文内容为空，请等待流式生成完成",
            "state": _extract_review_info(current_state),
        }

    # 构建更新
    update = {"review_status": "approved" if approved else "pending"}

    if modified_content:
        if review_type == "outline":
            update["outline"] = modified_content
        elif review_type == "content":
            update["chapter_content"] = modified_content
        update["review_status"] = "approved"  # 修改即视为通过

    # 更新状态并恢复执行
    workflow.update_state(config, update)

    if review_type == "content" and approved:
        # 正文审核通过：post_update 包含大量 LLM 调用，异步启动后立即返回
        task = asyncio.create_task(_run_post_update(config))
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)
        return {
            "thread_id": thread_id,
            "status": "updating",
            "state": _extract_review_info(current_state),
        }

    # 大纲审核：同步执行（writer 节点较快）
    result = None
    async for event in workflow.astream(None, config):
        result = event

    # 获取新状态
    snapshot = workflow.get_state(config)

    if not snapshot.next:
        return {
            "thread_id": thread_id,
            "status": "completed",
            "state": _extract_review_info(snapshot.values),
        }

    return {
        "thread_id": thread_id,
        "status": "waiting_for_review",
        "next_node": snapshot.next,
        "state": _extract_review_info(snapshot.values),
    }


async def select_version(
    thread_id: str,
    version: str,
    manual_edit: str | None = None,
) -> dict:
    """
    用户选择版本后，将选定内容写入 chapter_content 并触发 post_update。

    Args:
        thread_id: 线程 ID
        version: "original" 或 "fixed"
        manual_edit: 用户手动编辑的内容（可选）

    Returns:
        包含状态的字典
    """
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = workflow.get_state(config)
    current_state = snapshot.values

    if not current_state:
        return {"thread_id": thread_id, "status": "error", "error": "线程不存在"}

    if version == "original":
        chosen = manual_edit or current_state.get("original_content") or current_state.get("chapter_content", "")
    elif version == "fixed":
        chosen = manual_edit or current_state.get("fixed_content") or current_state.get("chapter_content", "")
    else:
        return {"thread_id": thread_id, "status": "error", "error": f"无效版本: {version}"}

    if not chosen:
        return {"thread_id": thread_id, "status": "error", "error": "所选版本内容为空"}

    workflow.update_state(config, {
        "chapter_content": chosen,
        "selected_version": version,
        "review_status": "approved",
    })

    # 后台执行 post_update
    task = asyncio.create_task(_run_post_update(config))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    return {
        "thread_id": thread_id,
        "status": "updating",
        "selected_version": version,
    }


async def _run_post_update(config: dict):
    """
    后台执行 post_update 节点。

    直接调用 post_update_node 函数，然后更新 graph state。
    不依赖 workflow.astream 恢复（interrupt_before 可能导致再次暂停）。
    """

    try:
        _logger.info("post_update started in background")

        # 获取当前完整状态
        snapshot = workflow.get_state(config)
        state = snapshot.values

        # 直接调用 post_update_node（绕过 LangGraph interrupt 机制）
        result = await post_update_node(state)
        _logger.info("post_update_node returned: %s", list(result.keys()) if result else "empty")

        # 将结果写回 graph state，使 /status 能检测到完成
        workflow.update_state(config, result)

        # 获取最终快照确认
        final = workflow.get_state(config)
        _logger.info("post_update completed — chapter_id=%s review_status=%s",
                      final.values.get("chapter_id"), final.values.get("review_status"))
    except Exception as e:
        _logger.error("post_update failed: %s", e, exc_info=True)
        # 写入错误状态，让前端轮询能感知到失败
        try:
            workflow.update_state(config, {"error": f"状态更新失败: {e}"})
        except Exception:
            _logger.error("Failed to write error state", exc_info=True)


def _extract_review_info(state: dict) -> dict:
    """提取供前端展示的状态信息"""
    return {
        "novel_id": state.get("novel_id", ""),
        "chapter_no": state.get("chapter_no", 0),
        "outline": state.get("outline", ""),
        "chapter_content": state.get("chapter_content", ""),
        "review_type": state.get("review_type", ""),
        "review_status": state.get("review_status", ""),
        "chapter_id": state.get("chapter_id", ""),
        "original_content": state.get("original_content", ""),
        "fixed_content": state.get("fixed_content", ""),
        "llm_validation_report": state.get("llm_validation_report"),
        "selected_version": state.get("selected_version", ""),
    }


def get_state(thread_id: str) -> dict | None:
    """获取工作流当前状态"""
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = workflow.get_state(config)
    if not snapshot.values:
        return None
    return snapshot.values


def update_state(thread_id: str, update: dict):
    """更新工作流状态"""
    config = {"configurable": {"thread_id": thread_id}}
    workflow.update_state(config, update)
