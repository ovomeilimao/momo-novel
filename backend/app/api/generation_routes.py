"""
章节生成工作流 API — 核心接口

- POST /generate/start — 启动章节生成
- POST /generate/review — 提交审核结果（大纲/正文）
- GET  /generate/status — 查询工作流状态
- GET  /generate/stream/outline — SSE 流式生成大纲
- GET  /generate/stream/content — SSE 流式生成正文
"""

import json
import logging
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional

from app.schemas.schemas import GenerateChapterRequest, ReviewRequest
from app.graph.runner import start_generation, resume_after_review, select_version, get_state, update_state
from app.validators.llm_validator import LLMValidator
from app.validators.cross_chapter_validator import detect_cross_chapter_repetition

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/generate", tags=["generation"])


class GenerateResponse(BaseModel):
    thread_id: str
    status: str
    next_node: Optional[list] = None
    state: dict


@router.post("/start", response_model=GenerateResponse)
async def start_chapter_generation(req: GenerateChapterRequest):
    """
    启动章节生成工作流。

    工作流会执行：
    1. 上下文检索
    2. 大纲生成
    然后在"大纲审核"节点前暂停，等待用户审核。
    """
    result = await start_generation(
        novel_id=str(req.novel_id),
        chapter_no=req.chapter_no,
        user_instruction=req.user_instruction,
    )
    return GenerateResponse(**result)


class FactItem(BaseModel):
    category: str
    item: str
    value: str


class ReviewSubmission(BaseModel):
    thread_id: str
    approved: bool
    modified_content: Optional[str] = None
    facts: Optional[list[FactItem]] = None


@router.post("/review", response_model=GenerateResponse)
async def submit_review(req: ReviewSubmission):
    """
    提交审核结果。

    - 审核大纲后：通过 → 进入正文生成；修改 → 使用修改后的大纲
    - 审核正文后：通过 → 进入状态更新闭环；修改 → 使用修改后的正文
    """
    # 如果携带了数据事实，先批量保存
    if req.facts:
        import uuid
        from app.core.database import AsyncSessionLocal
        from app.repository.repositories import FactRepository

        state = get_state(req.thread_id)
        if state:
            novel_id = uuid.UUID(state["novel_id"])
            chapter_no = state.get("chapter_no", 1)
            async with AsyncSessionLocal() as session:
                repo = FactRepository(session)
                for f in req.facts:
                    await repo.create(
                        novel_id=novel_id,
                        category=f.category,
                        item=f.item,
                        value=f.value,
                        source_chapter=chapter_no,
                    )
                await session.commit()
            logger.info("saved %d facts for thread %s", len(req.facts), req.thread_id)

    result = await resume_after_review(
        thread_id=req.thread_id,
        approved=req.approved,
        modified_content=req.modified_content,
    )
    return GenerateResponse(**result)


class SelectVersionRequest(BaseModel):
    thread_id: str
    version: str  # "original" 或 "fixed"
    manual_edit: Optional[str] = None  # 用户手动编辑的内容


@router.post("/select-version")
async def select_content_version(req: SelectVersionRequest):
    """
    用户选择版本入库。

    - version="original" → 使用 LLM 修复前的原文
    - version="fixed" → 使用 LLM 修复后的版本
    - manual_edit → 用户手动编辑的内容（可选，优先级最高）

    选择后自动触发 post_update 后台任务。
    """
    result = await select_version(
        thread_id=req.thread_id,
        version=req.version,
        manual_edit=req.manual_edit,
    )
    return result


@router.get("/status/{thread_id}")
async def get_generation_status(thread_id: str):
    """查询工作流当前状态"""
    from app.graph.runner import workflow

    config = {"configurable": {"thread_id": thread_id}}
    try:
        snapshot = workflow.get_state(config)
        if not snapshot.values:
            return {"thread_id": thread_id, "status": "not_found"}

        review_status = snapshot.values.get("review_status", "")

        if review_status == "completed":
            # post_update_node 已执行完毕
            status = "completed"
        elif review_status == "approved":
            # 正文审核已通过，post_update 正在后台执行
            status = "updating"
        elif not snapshot.next:
            # 没有下一步且非 completed/approved（异常兜底）
            status = "completed"
        else:
            status = "waiting_for_review"

        return {
            "thread_id": thread_id,
            "status": status,
            "next_node": list(snapshot.next) if snapshot.next else [],
            "review_type": snapshot.values.get("review_type", ""),
            "outline": snapshot.values.get("outline", ""),
            "chapter_content": snapshot.values.get("chapter_content", ""),
            "chapter_id": snapshot.values.get("chapter_id", ""),
            "validation_report": snapshot.values.get("validation_report"),
            "audit_report": snapshot.values.get("audit_report"),
            "error": snapshot.values.get("error"),
            # 双版本支持
            "original_content": snapshot.values.get("original_content"),
            "fixed_content": snapshot.values.get("fixed_content"),
            "llm_validation_report": snapshot.values.get("llm_validation_report"),
            "selected_version": snapshot.values.get("selected_version"),
        }
    except Exception as e:
        logger.error("get_generation_status failed for thread %s: %s", thread_id, e, exc_info=True)
        return {"thread_id": thread_id, "status": "error", "error": str(e)}


def _sse_event(event: str, data: dict) -> str:
    """格式化 SSE 事件"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/stream/outline")
async def stream_outline(thread_id: str):
    """SSE 流式生成大纲"""

    async def generate():
        try:
            state = get_state(thread_id)
            if not state:
                yield _sse_event("error", {"message": "工作流状态不存在"})
                return

            context_text = state.get("context_text", "")
            chapter_no = state.get("chapter_no", 0)
            user_instruction = state.get("user_instruction", "")

            if not context_text:
                yield _sse_event("error", {"message": "上下文未准备好"})
                return

            from app.agents.planner import generate_outline_stream

            full_text = ""
            async for token in generate_outline_stream(context_text, chapter_no, user_instruction):
                full_text += token
                yield _sse_event("token", {"text": token})

            # 大纲结构校验（零 LLM 成本）
            from app.validators.outline_validator import validate_outline
            outline_clean = full_text.strip()
            passed, issues = validate_outline(outline_clean)

            # 更新 graph state
            update_state(thread_id, {
                "outline": outline_clean,
                "review_status": "pending",
                "review_type": "outline",
                "outline_validation": {"passed": passed, "issues": issues},
            })

            yield _sse_event("done", {
                "outline": outline_clean,
                "outline_validation": {"passed": passed, "issues": issues},
            })

        except Exception as e:
            logger.error("stream_outline failed: %s", e)
            yield _sse_event("error", {"message": str(e)})

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/stream/content")
async def stream_content(thread_id: str):
    """SSE 流式生成正文"""

    async def generate():
        try:
            state = get_state(thread_id)
            if not state:
                yield _sse_event("error", {"message": "工作流状态不存在"})
                return

            outline = state.get("outline", "")
            chapter_no = state.get("chapter_no", 0)
            user_instruction = state.get("user_instruction", "")
            context = state.get("context", {})

            if not outline:
                yield _sse_event("error", {"message": "大纲未准备好"})
                return

            from app.skills import skill_loader

            skill = skill_loader.get("writing")
            if not skill:
                yield _sse_event("error", {"message": "WritingSkill 未加载"})
                return

            skill_context = {
                "characters": context.get("characters", []),
                "recent_chapters": context.get("recent_chapters", []),
                "foreshadowings": context.get("open_foreshadowings", []),
                "world_settings": context.get("world_settings", []),
                "key_events": context.get("key_events", []),
                "facts": context.get("facts", []),
            }

            full_text = ""
            async for token in skill.write_content_stream(
                chapter_no=chapter_no,
                context=skill_context,
                outline=outline,
                user_instruction=user_instruction,
            ):
                full_text += token
                yield _sse_event("token", {"text": token})

            # LLM 校验 + 修复（单次调用）
            content_clean = full_text.strip()
            yield _sse_event("validating", {"message": "正在校验和修复..."})

            validator = LLMValidator()
            llm_result = await validator.validate_and_fix(
                content=content_clean,
                chapter_no=chapter_no,
                outline=outline,
            )

            # 跨章重复检测（regex，无 LLM 成本）
            recent_chapters = context.get("recent_chapters", [])
            if recent_chapters:
                recent_content = "\n".join(
                    ch.get("content", "") for ch in recent_chapters[-3:]
                )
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

            # 更新 graph state（存储双版本）
            update_state(thread_id, {
                "chapter_content": content_clean,
                "original_content": content_clean,
                "fixed_content": llm_result.fixed_content,
                "review_status": "pending",
                "review_type": "content",
                "validation_report": validation_dict,
                "llm_validation_report": validation_dict,
            })

            yield _sse_event("done", {
                "content": content_clean,
                "original_content": content_clean,
                "fixed_content": llm_result.fixed_content,
                "validation_report": validation_dict,
            })

        except Exception as e:
            logger.error("stream_content failed: %s", e)
            yield _sse_event("error", {"message": str(e)})

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
