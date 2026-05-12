"""
NovelArchitect API — 小说蓝图设计对话系统

- POST /architect/chat              — 与 Agent 对话
- GET  /architect/history/{novel_id} — 获取对话历史
- POST /architect/blueprint/generate — 从对话生成蓝图
- PUT  /architect/blueprint/{novel_id} — 更新蓝图
- GET  /architect/blueprint/{novel_id} — 获取当前蓝图
- GET  /architect/progress/{novel_id}  — 获取小说进度
"""

import logging
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import Optional
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.models import Novel, NovelSetting, NovelBlueprint, ArchitectConversation
from app.repository.repositories import SettingRepository
from app.agents import novel_architect

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/architect", tags=["architect"])


# ------------------------------------------------------------------
# Request / Response 模型
# ------------------------------------------------------------------

class ChatRequest(BaseModel):
    novel_id: str
    message: str


class ChatResponse(BaseModel):
    reply: str
    suggest_blueprint: bool
    blueprint_updated: bool = False


class GenerateBlueprintRequest(BaseModel):
    novel_id: str


class UpdateBlueprintRequest(BaseModel):
    blueprint: dict
    instruction: Optional[str] = None  # 如果提供，做局部修改


class PatchBlueprintRequest(BaseModel):
    field: str  # 支持点号路径，如 "protagonist.name"、"world_setting.background"
    value: str | int | float | bool | list | dict | None = None


# ------------------------------------------------------------------
# 蓝图 → novel_settings 同步
# ------------------------------------------------------------------

async def _sync_blueprint_to_settings(db: AsyncSession, novel_id, blueprint: dict):
    """将蓝图中的世界观设定同步到 novel_settings 表（不包含角色信息）。"""
    setting_repo = SettingRepository(db)

    # 先删除该小说已有的蓝图相关设定（避免重复）
    existing = await setting_repo.list_by_novel(novel_id)
    for s in existing:
        if s.category in ("世界观", "修炼体系", "金手指/系统", "势力", "核心卖点"):
            await db.delete(s)
    await db.flush()

    ws = blueprint.get("world_setting", {})
    ps = ws.get("power_system", {})

    # 世界观背景
    if ws.get("background"):
        await setting_repo.create(novel_id=novel_id, category="世界观", content=ws["background"], priority=10)

    # 修炼体系
    if ps:
        levels = ps.get("levels", [])
        content = f"{ps.get('name', '未知')}：{' → '.join(levels)}"
        if ps.get("core_mechanic"):
            content += f"\n核心机制：{ps['core_mechanic']}"
        await setting_repo.create(novel_id=novel_id, category="修炼体系", content=content, priority=9)

    # 金手指/系统
    if ws.get("core_mechanic"):
        await setting_repo.create(novel_id=novel_id, category="金手指/系统", content=ws["core_mechanic"], priority=9)

    # 势力
    factions = ws.get("factions", [])
    if factions:
        lines = [f"- {f['name']}：{f['description']}（{f.get('stance', '中立')}）" for f in factions]
        await setting_repo.create(novel_id=novel_id, category="势力", content="\n".join(lines), priority=7)

    # 核心卖点
    selling = blueprint.get("selling_points", [])
    if selling:
        await setting_repo.create(novel_id=novel_id, category="核心卖点", content="\n".join(selling), priority=6)

    await db.flush()


# ------------------------------------------------------------------
# 对话接口
# ------------------------------------------------------------------

@router.post("/chat", response_model=ChatResponse)
async def architect_chat(req: ChatRequest, db: AsyncSession = Depends(get_db)):
    """
    与 NovelArchitect Agent 对话。
    用户消息和 Agent 回复都会存入 architect_conversations 表。
    """
    from uuid import UUID

    novel_id = UUID(req.novel_id)

    # 读取对话历史
    stmt = (
        select(ArchitectConversation)
        .where(ArchitectConversation.novel_id == novel_id)
        .order_by(ArchitectConversation.created_at)
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()
    history = [{"role": r.role, "content": r.content} for r in rows]

    # 读取当前蓝图
    blueprint_stmt = (
        select(NovelBlueprint)
        .where(NovelBlueprint.novel_id == novel_id)
        .order_by(desc(NovelBlueprint.version))
        .limit(1)
    )
    bp_result = await db.execute(blueprint_stmt)
    bp_row = bp_result.scalar_one_or_none()
    current_blueprint = bp_row.blueprint if bp_row else None

    # 读取小说进度
    novel_stmt = select(Novel).where(Novel.id == novel_id)
    novel_result = await db.execute(novel_stmt)
    novel = novel_result.scalar_one_or_none()
    novel_progress = None
    if novel:
        from app.models.models import Chapter, Character, NovelSetting

        # 章节进度
        ch_count_stmt = (
            select(Chapter)
            .where(Chapter.novel_id == novel_id)
            .order_by(desc(Chapter.chapter_no))
            .limit(1)
        )
        ch_result = await db.execute(ch_count_stmt)
        last_ch = ch_result.scalar_one_or_none()
        total_chapters = last_ch.chapter_no if last_ch else 0

        # 世界观设定
        settings_stmt = (
            select(NovelSetting)
            .where(NovelSetting.novel_id == novel_id)
            .order_by(desc(NovelSetting.priority))
        )
        settings_result = await db.execute(settings_stmt)
        settings = settings_result.scalars().all()
        settings_text = "\n".join(f"[{s.category}] {s.content}" for s in settings)

        # 角色
        chars_stmt = select(Character).where(Character.novel_id == novel_id)
        chars_result = await db.execute(chars_stmt)
        chars = chars_result.scalars().all()
        chars_text = "\n".join(f"- {c.name}：{c.base_identity}" for c in chars)

        # 最近 3 章摘要
        recent_stmt = (
            select(Chapter)
            .where(Chapter.novel_id == novel_id)
            .order_by(desc(Chapter.chapter_no))
            .limit(3)
        )
        recent_result = await db.execute(recent_stmt)
        recent_chs = list(reversed(recent_result.scalars().all()))
        recent_text = "\n".join(
            f"第{ch.chapter_no}章 {ch.title}：{ch.summary}" for ch in recent_chs if ch.summary
        )

        novel_progress = {
            "total_chapters": total_chapters,
            "current_stage": f"已完成 {total_chapters} 章",
            "recent_summary": last_ch.summary if last_ch and last_ch.summary else "",
            "settings": settings_text,
            "characters": chars_text,
            "recent_chapters": recent_text,
        }

    # 调用 Agent
    response = await novel_architect.chat(
        message=req.message,
        history=history,
        blueprint=current_blueprint,
        novel_progress=novel_progress,
    )

    # 存储用户消息
    user_msg = ArchitectConversation(novel_id=novel_id, role="user", content=req.message)
    db.add(user_msg)

    # 存储 Agent 回复
    agent_msg = ArchitectConversation(novel_id=novel_id, role="assistant", content=response["reply"])
    db.add(agent_msg)

    # 检测 tool_calls → 自动更新蓝图
    tool_calls = response.get("tool_calls", [])
    has_write_blueprint_tool = any(tc["name"] == "write_blueprint" for tc in tool_calls)

    # Fallback: 关键词匹配（兼容不支持 tool calling 的 provider）
    if not has_write_blueprint_tool:
        suggest_keywords = [
            "整理成", "整理一份", "整理蓝图", "帮你整理", "帮你整理成",
            "生成蓝图", "出蓝图", "写进蓝图", "更新蓝图",
        ]
        agent_suggests = any(k in response["reply"] for k in suggest_keywords)
        _confirm_keywords = ["行", "可以", "好", "没问题", "就这样", "ok", "OK", "嗯", "对", "是的", "确认"]
        user_msg_stripped = req.message.strip()
        is_short_confirm = len(user_msg_stripped) <= 6 and any(k in user_msg_stripped for k in _confirm_keywords)
        has_write_blueprint_tool = agent_suggests and is_short_confirm

    blueprint_updated = False
    if has_write_blueprint_tool:
        try:
            # 获取完整对话历史（包含刚存的消息）
            all_conv_stmt = (
                select(ArchitectConversation)
                .where(ArchitectConversation.novel_id == novel_id)
                .order_by(ArchitectConversation.created_at)
            )
            all_conv_result = await db.execute(all_conv_stmt)
            all_rows = all_conv_result.scalars().all()
            full_conversation = [{"role": r.role, "content": r.content} for r in all_rows]

            blueprint = await novel_architect.generate_blueprint(
                conversation=full_conversation,
                current_blueprint=current_blueprint,
            )

            if current_blueprint:
                bp_row.blueprint = blueprint
                bp_row.version = bp_row.version + 1
            else:
                new_bp = NovelBlueprint(novel_id=novel_id, blueprint=blueprint, version=1)
                db.add(new_bp)

            await _sync_blueprint_to_settings(db, novel_id, blueprint)
            blueprint_updated = True
            logger.info("Blueprint auto-updated from tool call for novel %s", novel_id)
        except Exception as e:
            logger.warning("Auto blueprint update failed: %s", e)

    await db.commit()

    return ChatResponse(
        reply=response["reply"],
        suggest_blueprint=has_write_blueprint_tool,
        blueprint_updated=blueprint_updated,
    )


# ------------------------------------------------------------------
# 对话历史
# ------------------------------------------------------------------

@router.get("/history/{novel_id}")
async def get_architect_history(novel_id: str, db: AsyncSession = Depends(get_db)):
    """获取指定小说的 Architect 对话历史。"""
    from uuid import UUID

    stmt = (
        select(ArchitectConversation)
        .where(ArchitectConversation.novel_id == UUID(novel_id))
        .order_by(ArchitectConversation.created_at)
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()

    return [
        {
            "id": str(r.id),
            "role": r.role,
            "content": r.content,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/history/{novel_id}/clear")
async def clear_architect_history(novel_id: str, db: AsyncSession = Depends(get_db)):
    """清空指定小说的 Architect 对话历史（开启新会话）。蓝图保留。"""
    from uuid import UUID

    stmt = (
        select(ArchitectConversation)
        .where(ArchitectConversation.novel_id == UUID(novel_id))
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()

    for row in rows:
        await db.delete(row)

    await db.commit()
    return {"message": "对话已清空", "deleted": len(rows)}


# ------------------------------------------------------------------
# 蓝图管理
# ------------------------------------------------------------------

@router.post("/blueprint/generate")
async def generate_blueprint(req: GenerateBlueprintRequest, db: AsyncSession = Depends(get_db)):
    """从对话历史中生成完整蓝图。"""
    from uuid import UUID

    novel_id = UUID(req.novel_id)

    # 读取完整对话
    stmt = (
        select(ArchitectConversation)
        .where(ArchitectConversation.novel_id == novel_id)
        .order_by(ArchitectConversation.created_at)
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()
    conversation = [{"role": r.role, "content": r.content} for r in rows]

    if not conversation:
        return {"error": "没有对话历史，请先与 Agent 对话"}

    # 读取当前蓝图（如有，做增量更新）
    bp_stmt = (
        select(NovelBlueprint)
        .where(NovelBlueprint.novel_id == novel_id)
        .order_by(desc(NovelBlueprint.version))
        .limit(1)
    )
    bp_result = await db.execute(bp_stmt)
    bp_row = bp_result.scalar_one_or_none()
    current_blueprint = bp_row.blueprint if bp_row else None

    # 生成蓝图
    blueprint = await novel_architect.generate_blueprint(
        conversation=conversation,
        current_blueprint=current_blueprint,
    )

    # 存储蓝图
    if bp_row:
        # 更新已有蓝图
        bp_row.blueprint = blueprint
        bp_row.version = bp_row.version + 1
    else:
        # 创建新蓝图
        new_bp = NovelBlueprint(novel_id=novel_id, blueprint=blueprint, version=1)
        db.add(new_bp)

    # 同步到 novel_settings
    await _sync_blueprint_to_settings(db, novel_id, blueprint)

    await db.commit()

    return {"blueprint": blueprint, "message": "蓝图生成成功"}


@router.get("/blueprint/{novel_id}")
async def get_blueprint(novel_id: str, db: AsyncSession = Depends(get_db)):
    """获取当前小说蓝图。"""
    from uuid import UUID

    stmt = (
        select(NovelBlueprint)
        .where(NovelBlueprint.novel_id == UUID(novel_id))
        .order_by(desc(NovelBlueprint.version))
        .limit(1)
    )
    result = await db.execute(stmt)
    bp = result.scalar_one_or_none()

    if not bp:
        return {"blueprint": None, "message": "尚未生成蓝图"}

    return {
        "blueprint": bp.blueprint,
        "version": bp.version,
        "updated_at": bp.updated_at.isoformat() if bp.updated_at else None,
    }


@router.put("/blueprint/{novel_id}")
async def update_blueprint(
    novel_id: str,
    req: UpdateBlueprintRequest,
    db: AsyncSession = Depends(get_db),
):
    """更新蓝图。支持整体替换或局部修改。"""
    from uuid import UUID

    uid = UUID(novel_id)

    # 读取当前蓝图
    stmt = (
        select(NovelBlueprint)
        .where(NovelBlueprint.novel_id == uid)
        .order_by(desc(NovelBlueprint.version))
        .limit(1)
    )
    result = await db.execute(stmt)
    bp_row = result.scalar_one_or_none()

    if req.instruction and bp_row:
        # 局部修改模式
        # 读取对话历史作为上下文
        conv_stmt = (
            select(ArchitectConversation)
            .where(ArchitectConversation.novel_id == uid)
            .order_by(ArchitectConversation.created_at)
        )
        conv_result = await db.execute(conv_stmt)
        conv_rows = conv_result.scalars().all()
        conversation = [{"role": r.role, "content": r.content} for r in conv_rows]

        blueprint = await novel_architect.refine_blueprint(
            current_blueprint=bp_row.blueprint,
            instruction=req.instruction,
            conversation=conversation,
        )
    else:
        # 整体替换模式
        blueprint = req.blueprint

    if bp_row:
        bp_row.blueprint = blueprint
        bp_row.version = bp_row.version + 1
    else:
        new_bp = NovelBlueprint(novel_id=uid, blueprint=blueprint, version=1)
        db.add(new_bp)

    # 同步到 novel_settings
    await _sync_blueprint_to_settings(db, uid, blueprint)

    await db.commit()

    return {"blueprint": blueprint, "message": "蓝图更新成功"}


@router.patch("/blueprint/{novel_id}")
async def patch_blueprint(
    novel_id: str,
    req: PatchBlueprintRequest,
    db: AsyncSession = Depends(get_db),
):
    """直接修改蓝图的指定字段。支持点号路径，如 protagonist.name、world_setting.background。"""
    from uuid import UUID

    uid = UUID(novel_id)

    # 读取当前蓝图
    stmt = (
        select(NovelBlueprint)
        .where(NovelBlueprint.novel_id == uid)
        .order_by(desc(NovelBlueprint.version))
        .limit(1)
    )
    result = await db.execute(stmt)
    bp_row = result.scalar_one_or_none()

    if not bp_row:
        return {"error": "尚未生成蓝图，请先生成"}

    import copy
    import json as _json

    blueprint = copy.deepcopy(bp_row.blueprint)

    # 按点号路径设置值
    parts = req.field.split(".")
    target = blueprint
    for part in parts[:-1]:
        # 支持数组索引：supporting_characters.0.name
        if part.isdigit() and isinstance(target, list):
            idx = int(part)
            if idx >= len(target):
                return {"error": f"数组索引越界：{part}（长度 {len(target)}）"}
            target = target[idx]
        elif part in target:
            target = target[part]
        else:
            return {"error": f"字段路径不存在：{req.field}（找不到 '{part}'）"}

    last_key = parts[-1]
    if last_key.isdigit() and isinstance(target, list):
        idx = int(last_key)
        if idx >= len(target):
            return {"error": f"数组索引越界：{last_key}（长度 {len(target)}）"}
        target[idx] = req.value
    elif isinstance(target, dict):
        target[last_key] = req.value
    else:
        return {"error": f"无法设置字段：目标不是对象或数组"}

    # 保存
    bp_row.blueprint = blueprint
    bp_row.version = bp_row.version + 1

    await _sync_blueprint_to_settings(db, uid, blueprint)
    await db.commit()

    return {"blueprint": blueprint, "message": f"字段 {req.field} 已更新"}


# ------------------------------------------------------------------
# 小说进度
# ------------------------------------------------------------------

@router.get("/progress/{novel_id}")
async def get_novel_progress(novel_id: str, db: AsyncSession = Depends(get_db)):
    """获取小说当前进度，用于 Agent 对话时参考。"""
    from uuid import UUID
    from sqlalchemy import func
    from app.models.models import Chapter

    uid = UUID(novel_id)

    # 小说基本信息
    novel_stmt = select(Novel).where(Novel.id == uid)
    novel_result = await db.execute(novel_stmt)
    novel = novel_result.scalar_one_or_none()
    if not novel:
        return {"error": "小说不存在"}

    # 最新章节
    ch_stmt = (
        select(Chapter)
        .where(Chapter.novel_id == uid)
        .order_by(desc(Chapter.chapter_no))
        .limit(1)
    )
    ch_result = await db.execute(ch_stmt)
    last_ch = ch_result.scalar_one_or_none()

    # 总章节数
    count_stmt = select(func.count()).select_from(Chapter).where(Chapter.novel_id == uid)
    count_result = await db.execute(count_stmt)
    total = count_result.scalar() or 0

    # 蓝图状态
    bp_stmt = (
        select(NovelBlueprint)
        .where(NovelBlueprint.novel_id == uid)
        .order_by(desc(NovelBlueprint.version))
        .limit(1)
    )
    bp_result = await db.execute(bp_stmt)
    bp = bp_result.scalar_one_or_none()

    return {
        "novel_id": str(uid),
        "title": novel.title,
        "total_chapters": total,
        "last_chapter_no": last_ch.chapter_no if last_ch else 0,
        "last_chapter_title": last_ch.title if last_ch else "",
        "has_blueprint": bp is not None,
        "blueprint_version": bp.version if bp else 0,
    }
