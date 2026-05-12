"""
编剧 Agent（Planner）— 负责：
- 综合 Context 生成当前章节大纲
- 包含：剧情大纲、关键事件、伏笔设计
"""

import logging
from typing import AsyncIterator

from langchain_core.messages import SystemMessage, HumanMessage
from app.core.llm import create_llm

logger = logging.getLogger(__name__)

_llm = create_llm(temperature=0.7, max_tokens=2048)


def _build_outline_messages(
    context_text: str,
    chapter_no: int,
    user_instruction: str = "",
) -> list:
    """构建大纲生成的消息列表"""
    # 用户指示放在 SystemMessage 的硬性要求中，确保模型重视
    instruction_block = ""
    if user_instruction:
        instruction_block = f"""
【最高优先级 — 用户指示】
用户的创作意图必须贯穿大纲始终。你必须在大纲的每个段落（剧情大纲、关键事件、角色表现）中体现以下指示：
"{user_instruction}"
这是硬性约束，不是建议。如果上下文信息和用户指示冲突，以用户指示为准。"""

    return [
        SystemMessage(content=f"""你是一位经验丰富的小说编剧。根据提供的上下文信息，为第 {chapter_no} 章设计详细的剧情大纲。
{instruction_block}
你必须：
1. 保持与前文的连贯性，不能出现矛盾
2. 合理推进角色弧线
3. 考虑伏笔的推进或回收
4. 设计有张力的情节
{"5. 用户指示是最高优先级，大纲的每个部分都必须体现用户的创作意图" if user_instruction else ""}

请输出以下内容：
## 章节标题
（为本章起一个标题）

## 剧情大纲
（详细的剧情展开，300-500字）
{"（必须体现用户指示：「" + user_instruction + "」）" if user_instruction else ""}

## 关键事件
（列出本章 3-5 个关键事件）

## 角色表现
（涉及的角色及其在本章的表现要点）

## 伏笔设计
（如有新伏笔需要埋设，或旧伏笔可以推进/回收，在此说明。如果没有则写"无"）
"""),
        HumanMessage(content=f"当前上下文信息：\n{context_text}"),
    ]


async def generate_outline(
    context_text: str,
    chapter_no: int,
    user_instruction: str = "",
) -> str:
    """非流式生成大纲"""
    messages = _build_outline_messages(context_text, chapter_no, user_instruction)
    try:
        response = await _llm.ainvoke(messages)
        return response.content.strip()
    except Exception as e:
        logger.error("planner LLM call failed: %s", e)
        raise RuntimeError(f"大纲生成失败: {e}") from e


async def generate_outline_stream(
    context_text: str,
    chapter_no: int,
    user_instruction: str = "",
) -> AsyncIterator[str]:
    """流式生成大纲，逐 token yield 文本"""
    messages = _build_outline_messages(context_text, chapter_no, user_instruction)
    try:
        async for chunk in _llm.astream(messages):
            if chunk:
                yield chunk
    except Exception as e:
        logger.error("planner stream LLM call failed: %s", e)
        raise RuntimeError(f"大纲生成失败: {e}") from e
