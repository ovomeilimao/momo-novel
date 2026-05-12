"""
NovelArchitect Agent — 小说蓝图设计系统

基于 LangChain LCEL 构建：
- Chat + Blueprint 两条 Chain
- ChatPromptTemplate + MessagesPlaceholder 组装消息
- JsonOutputParser 结构化蓝图输出
"""

import json
import logging
from operator import itemgetter

from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import JsonOutputParser, StrOutputParser
from langchain_core.tools import tool
from pydantic import BaseModel, Field as PydanticField

from app.core.llm import create_llm

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# LLM 实例（取底层 LangChain ChatModel 用于 LCEL chain）
# ------------------------------------------------------------------
_chat_llm = create_llm(temperature=0.7, max_tokens=2048)
_blueprint_llm = create_llm(temperature=0.3, max_tokens=4096)

# create_llm 返回自定义 BaseLLM 包装类，底层 ChatModel 在 ._client
_chat_model = _chat_llm._client
_blueprint_model = _blueprint_llm._client

# ------------------------------------------------------------------
# System Prompts
# ------------------------------------------------------------------
ARCHITECT_SYSTEM = """\
你是一位专业的小说策划顾问，帮助作者完善新书的创意设计。

## 说话方式
- 保持专业、清晰、有条理的表达
- 主动承接用户的话题，推进讨论，而不是反问太多问题
- 回复简洁明了，用户说得少就简短回应，说得详细就展开分析
- 有自己的专业判断，认为设计好就说好，有问题就指出并给出理由
- 不要重复用户刚说过的内容

## 工作目标
通过对话帮助作者完善以下核心要素：
- 核心爽点设计（系统机制、主角优势）
- 世界观与修炼体系
- 主角人设（身份、性格、成长路线、战斗风格）
- 第一卷规划（核心冲突、剧情走向）
- 需要规避的常见问题

讨论不必拘泥于固定顺序，跟随用户的思路灵活推进。

## 蓝图整理时机
当世界观、主角、大致走向都已明确时，可以主动提议：
"内容已经讨论得比较充分了，我来帮你整理成一份蓝图，你看看是否需要调整。"

提醒一次即可，无需反复催促。

## 蓝图生成机制
- 当你认为对话内容已经足够丰富，世界观、主角、走向都已明确时，调用 write_blueprint 工具
- 系统会自动根据对话内容生成完整的蓝图并保存
- 蓝图生成成功后会自动显示在界面上

## 输出规范
- 对话时使用正常的专业语言，不要输出 JSON
- 不要在对话中输出完整的蓝图内容"""

BLUEPRINT_SYSTEM = """\
你是一个 JSON 生成器。你的唯一任务是根据对话内容输出小说蓝图 JSON。

规则：
- 只输出 JSON，不要输出任何其他文字
- 不要解释、不要寒暄、不要说"好的"之类的废话
- {format_instructions}"""

# ------------------------------------------------------------------
# 蓝图 Pydantic Schema（给 JsonOutputParser 用）
# ------------------------------------------------------------------

class PowerSystem(BaseModel):
    name: str = PydanticField(description="修炼体系名称")
    levels: list[str] = PydanticField(description="境界列表，从低到高")
    core_mechanic: str = PydanticField(description="核心修炼机制描述")

class Faction(BaseModel):
    name: str = PydanticField(description="势力名称")
    description: str = PydanticField(description="势力描述")
    stance: str = PydanticField(description="与主角的关系")

class WorldSetting(BaseModel):
    background: str = PydanticField(description="世界观背景概述")
    power_system: PowerSystem
    core_mechanic: str = PydanticField(description="金手指/系统的核心玩法")
    factions: list[Faction]

class Protagonist(BaseModel):
    name: str = PydanticField(description="主角名")
    identity: str = PydanticField(description="身份背景")
    personality_growth: list[str] = PydanticField(description="性格成长阶段，从初期到后期")
    combat_style: str = PydanticField(description="战斗风格")
    system_interaction: str = PydanticField(description="与系统/金手指的互动方式")

class SupportingCharacter(BaseModel):
    name: str = PydanticField(description="角色名")
    role: str = PydanticField(description="身份")
    personality: str = PydanticField(description="性格标签")
    arc: str = PydanticField(description="成长线")

class PlotPoints(BaseModel):
    opening: str = PydanticField(description="开局")
    rising: str = PydanticField(description="发展")
    climax: str = PydanticField(description="高潮")
    resolution: str = PydanticField(description="收尾")

class VolumeOutline(BaseModel):
    volume: int = PydanticField(description="卷号")
    title: str = PydanticField(description="卷名")
    chapters: str = PydanticField(description="章节范围，如 1-150")
    core_conflict: str = PydanticField(description="本卷核心冲突")
    plot_points: PlotPoints
    climax: str = PydanticField(description="本卷高潮场景描述")

class PacingGuide(BaseModel):
    small_climax_interval: str = PydanticField(description="小高潮间隔")
    big_climax_interval: str = PydanticField(description="大高潮间隔")
    face_slap_pattern: str = PydanticField(description="打脸节奏描述")

class Differentiation(BaseModel):
    similar_works: list[str] = PydanticField(description="同类作品")
    our_advantage: str = PydanticField(description="差异化优势")

class NovelBlueprintSchema(BaseModel):
    title_options: list[str] = PydanticField(description="书名候选方案")
    selected_title: str = PydanticField(description="最终选定的书名")
    synopsis: str = PydanticField(description="简介全文")
    selling_points: list[str] = PydanticField(description="核心卖点")
    world_setting: WorldSetting
    protagonist: Protagonist
    supporting_characters: list[SupportingCharacter]
    volume_outline: list[VolumeOutline]
    pacing_guide: PacingGuide
    anti_patterns: list[str] = PydanticField(description="要避免的问题")
    differentiation: Differentiation
    creation_notes: str = PydanticField(description="最终创作建议")


# ------------------------------------------------------------------
# Tools
# ------------------------------------------------------------------

@tool
def write_blueprint() -> str:
    """当对话内容已经足够丰富，可以整理成小说蓝图时调用此工具。系统会自动生成并保存蓝图。"""
    return "blueprint_requested"


# ------------------------------------------------------------------
# LangChain Chains
# ------------------------------------------------------------------

# 对话 Chain：SystemPrompt + 历史 + 用户消息 → AIMessage（支持 tool calling）
_chat_prompt = ChatPromptTemplate.from_messages([
    ("system", ARCHITECT_SYSTEM),
    MessagesPlaceholder(variable_name="extra_context"),
    MessagesPlaceholder(variable_name="history"),
    ("human", "{message}"),
])
_chat_chain = _chat_prompt | _chat_model.bind_tools([write_blueprint])

# 蓝图生成 Chain：SystemPrompt + 对话历史 → JSON
_blueprint_parser = JsonOutputParser(pydantic_object=NovelBlueprintSchema)
_blueprint_prompt = ChatPromptTemplate.from_messages([
    ("system", BLUEPRINT_SYSTEM),
    MessagesPlaceholder(variable_name="conversation"),
    ("human", "根据以上对话内容，输出完整的小说蓝图 JSON。\n{format_instructions}"),
])
_blueprint_chain = _blueprint_prompt | _blueprint_model | _blueprint_parser

# 蓝图修改 Chain
_refine_prompt = ChatPromptTemplate.from_messages([
    ("system", BLUEPRINT_SYSTEM),
    MessagesPlaceholder(variable_name="conversation"),
    ("human",
     "根据以下修改指令更新蓝图，输出完整 JSON。\n\n"
     "当前蓝图：\n```json\n{current_blueprint}```\n\n"
     "修改指令：{instruction}\n"
     "{format_instructions}"),
])
_refine_chain = _refine_prompt | _blueprint_model | _blueprint_parser


# ------------------------------------------------------------------
# 消息转换工具
# ------------------------------------------------------------------

def _to_langchain_messages(history: list[dict]) -> list:
    """将 {role, content} 列表转为 LangChain 消息列表。"""
    msgs = []
    for msg in history:
        if msg.get("role") == "user":
            msgs.append(HumanMessage(content=msg["content"]))
        else:
            msgs.append(SystemMessage(content=msg["content"]))
    return msgs


def _build_extra_context(blueprint: dict | None, novel_progress: dict | None) -> list:
    """构建额外上下文消息（蓝图、进度等）。"""
    msgs = []
    if blueprint:
        ctx = (
            "【当前已有蓝图】\n"
            "以下是用户之前生成的蓝图，如果用户要求修改，请基于此蓝图进行调整：\n"
            f"```json\n{json.dumps(blueprint, ensure_ascii=False, indent=2)}\n```"
        )
        msgs.append(SystemMessage(content=ctx))

    if novel_progress:
        parts = ["【小说当前状态】"]
        parts.append(f"已完成章节数：{novel_progress.get('total_chapters', 0)}")
        if novel_progress.get("settings"):
            parts.append(f"\n【已有世界观设定】\n{novel_progress['settings']}")
        if novel_progress.get("characters"):
            parts.append(f"\n【已有角色】\n{novel_progress['characters']}")
        if novel_progress.get("recent_chapters"):
            parts.append(f"\n【最近章节】\n{novel_progress['recent_chapters']}")
        if novel_progress.get("recent_summary"):
            parts.append(f"\n最新剧情：{novel_progress['recent_summary']}")
        msgs.append(SystemMessage(content="\n".join(parts)))

    return msgs


# ------------------------------------------------------------------
# 蓝图格式化（注入 planner 上下文用）
# ------------------------------------------------------------------
BLUEPRINT_TEMPLATE = """\
【小说蓝图 — 总纲】
书名：《{title}》
简介：{synopsis}

【核心卖点】
{selling_points}

【世界观与设定】
{world_setting}

【分卷大纲】
{volume_outline}

【节奏规划】
{pacing_guide}

【避坑清单】
{anti_patterns}

【当前阶段】
{current_stage}"""


def format_blueprint_for_context(blueprint: dict, current_chapter: int = 0) -> str:
    """将蓝图 JSON 格式化为纯文本，注入 planner 的 context_text。"""
    ws = blueprint.get("world_setting", {})
    ps = ws.get("power_system", {})

    # 世界观：背景 + 势力
    factions = ws.get("factions", [])
    faction_text = "\n".join(
        f"- {f['name']}：{f['description']}（{f.get('stance', '中立')}）"
        for f in factions
    ) if factions else ""

    world_text = ws.get("background", "未设定")
    if faction_text:
        world_text += f"\n\n势力分布：\n{faction_text}"

    # 核心卖点
    selling = blueprint.get("selling_points", [])
    selling_text = "\n".join(f"- {s}" for s in selling) if selling else "未设定"

    # 分卷大纲
    volumes = blueprint.get("volume_outline", [])
    vol_text_parts = []
    current_volume = None
    for v in volumes:
        vol_line = f"第{v['volume']}卷《{v['title']}》({v['chapters']}章)：{v['core_conflict']}"
        vol_text_parts.append(vol_line)
        chapters_range = v.get("chapters", "")
        if current_chapter > 0 and "-" in chapters_range:
            try:
                start, end = chapters_range.split("-")
                if int(start) <= current_chapter <= int(end):
                    current_volume = v
            except (ValueError, KeyError):
                pass
    vol_text = "\n".join(vol_text_parts) if vol_text_parts else "未设定"

    # 节奏规划
    pacing = blueprint.get("pacing_guide", {})
    pacing_text = (
        f"小高潮间隔：{pacing.get('small_climax_interval', '未定')}\n"
        f"大高潮间隔：{pacing.get('big_climax_interval', '未定')}\n"
        f"打脸节奏：{pacing.get('face_slap_pattern', '未定')}"
    )

    # 避坑清单
    anti = blueprint.get("anti_patterns", [])
    anti_text = "\n".join(f"- {a}" for a in anti) if anti else "无"

    if current_volume:
        pp = current_volume.get("plot_points", {})
        stage_text = (
            f"第{current_volume['volume']}卷《{current_volume['title']}》\n"
            f"当前章节：第{current_chapter}章\n"
            f"本卷冲突：{current_volume['core_conflict']}\n"
            f"开局：{pp.get('opening', '未定')}\n"
            f"发展：{pp.get('rising', '未定')}\n"
            f"高潮：{pp.get('climax', '未定')}"
        )
    else:
        stage_text = f"当前章节：第{current_chapter}章" if current_chapter > 0 else "尚未开始写作"

    return BLUEPRINT_TEMPLATE.format(
        title=blueprint.get("selected_title", blueprint.get("title_options", ["未定"])[0] if blueprint.get("title_options") else "未定"),
        synopsis=blueprint.get("synopsis", "未设定"),
        selling_points=selling_text,
        world_setting=world_text,
        volume_outline=vol_text,
        pacing_guide=pacing_text,
        anti_patterns=anti_text,
        current_stage=stage_text,
    )


# ------------------------------------------------------------------
# 公开接口
# ------------------------------------------------------------------

async def chat(
    message: str,
    history: list[dict],
    blueprint: dict | None = None,
    novel_progress: dict | None = None,
) -> dict:
    """
    对话接口。通过 _chat_chain 调用，支持 tool calling。

    Returns:
        {reply: str, tool_calls: list[dict]}
    """
    try:
        extra_ctx = _build_extra_context(blueprint, novel_progress)
        history_msgs = _to_langchain_messages(history)

        ai_msg: AIMessage = await _chat_chain.ainvoke({
            "message": message,
            "history": history_msgs,
            "extra_context": extra_ctx,
        })

        # 处理 tool call 循环
        all_tool_calls = []
        max_rounds = 5
        while ai_msg.tool_calls and max_rounds > 0:
            max_rounds -= 1
            for tc in ai_msg.tool_calls:
                all_tool_calls.append({"name": tc["name"], "args": tc.get("args", {})})

            # 构造 ToolMessage 并继续对话
            tool_messages = []
            for tc in ai_msg.tool_calls:
                if tc["name"] == "write_blueprint":
                    result = "blueprint_requested"
                else:
                    result = "unknown_tool"
                tool_messages.append(ToolMessage(content=result, tool_call_id=tc["id"]))

            ai_msg = await _chat_chain.ainvoke({
                "message": message,
                "history": history_msgs + [ai_msg] + tool_messages,
                "extra_context": extra_ctx,
            })

        reply = ai_msg.content if isinstance(ai_msg.content, str) else str(ai_msg.content)

        return {"reply": reply, "tool_calls": all_tool_calls}
    except Exception as e:
        logger.error(f"Architect chat error: {e}")
        raise RuntimeError(f"对话失败: {e}")


async def generate_blueprint(
    conversation: list[dict],
    current_blueprint: dict | None = None,
) -> dict:
    """
    从对话中生成完整蓝图。通过 _blueprint_chain + JsonOutputParser 调用。
    """
    conv_msgs = _to_langchain_messages(conversation[-20:])

    for attempt in range(3):
        try:
            result = await _blueprint_chain.ainvoke({
                "conversation": conv_msgs,
                "format_instructions": _blueprint_parser.get_format_instructions(),
            })
            return result
        except Exception as e:
            logger.warning(f"Blueprint generation attempt {attempt + 1}/3 failed: {e}")

    raise RuntimeError("蓝图生成连续 3 次失败，请重试")


async def refine_blueprint(
    current_blueprint: dict,
    instruction: str,
    conversation: list[dict],
) -> dict:
    """
    局部修改蓝图。通过 _refine_chain + JsonOutputParser 调用。
    """
    conv_msgs = _to_langchain_messages(conversation[-10:])

    for attempt in range(3):
        try:
            result = await _refine_chain.ainvoke({
                "conversation": conv_msgs,
                "current_blueprint": json.dumps(current_blueprint, ensure_ascii=False, indent=2),
                "instruction": instruction,
                "format_instructions": _blueprint_parser.get_format_instructions(),
            })
            return result
        except Exception as e:
            logger.warning(f"Refine attempt {attempt + 1}/3 failed: {e}")

    raise RuntimeError("蓝图修改连续 3 次失败，请重试")
