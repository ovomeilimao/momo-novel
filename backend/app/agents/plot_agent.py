"""
剧情管理 Agent — 负责：
- 检索剧情上下文
- 管理事件
- 生成章节摘要
"""

import logging
from langchain_core.messages import SystemMessage, HumanMessage
from app.core.llm import create_llm
from app.utils.json_parser import parse_llm_json

logger = logging.getLogger(__name__)
_llm = create_llm(temperature=0.3)


async def extract_events(chapter_content: str, chapter_summary: str) -> list[dict]:
    """从章节内容中提取关键事件"""
    messages = [
        SystemMessage(content="""你是一个小说剧情分析专家。请从以下章节内容中提取关键事件。

对每个事件，请输出：
- summary: 事件简要描述
- impact_level: 影响程度（1-5，5为最高）
- sequence: 在章节中的顺序（从1开始）

请以 JSON 数组格式输出，不要包含其他内容。
示例：[{"summary": "主角发现了古老的地图", "impact_level": 3, "sequence": 1}]"""),
        HumanMessage(content=f"章节摘要：{chapter_summary}\n\n章节正文：\n{chapter_content}"),
    ]
    response = await _llm.ainvoke(messages)
    return parse_llm_json(response.content, default=[{"summary": chapter_summary, "impact_level": 3, "sequence": 1}])


async def extract_facts(chapter_content: str, chapter_summary: str) -> list[dict]:
    """从章节内容中提取数值事实（价格、距离、年龄、数量、时间等）"""
    messages = [
        SystemMessage(content="""你是一个小说数值事实提取专家。请从章节内容中提取所有涉及具体数值的事实。

提取范围包括但不限于：
- 物价（粮食价格、商品价格、工钱等）
- 距离（路程、地名间距等）
- 年龄（角色年龄、年龄差等）
- 数量（人数、物品数量、粮食储量等）
- 时间（日期、天数、期限等）
- 其他（重量、尺寸、温度等任何有具体数值的信息）

对每个事实，请输出：
- category: 类别（物价/距离/年龄/数量/时间/其他）
- item: 事实名称（简短概括，如"米价"、"张老汉年龄"）
- value: 数值描述（保留原文表述，如"三文钱一斤"、"五十出头"）

注意：
- 只提取明确写出的数值，不要推测
- 保留原文的表述方式，不要标准化
- 如果同一事物在文中出现多次不同数值，只提取最新（最终确认）的那个

请以 JSON 数组格式输出，不要包含其他内容。
示例：[{"category": "物价", "item": "米价", "value": "三文钱一斤"}, {"category": "距离", "item": "王家村到县城", "value": "三十里路"}]
如果没有数值事实，输出空数组 []"""),
        HumanMessage(content=f"章节摘要：{chapter_summary}\n\n章节正文：\n{chapter_content}"),
    ]
    response = await _llm.ainvoke(messages)
    return parse_llm_json(response.content, default=[])


async def generate_summary(chapter_content: str) -> str:
    """生成章节摘要"""
    messages = [
        SystemMessage(content="你是一个小说编辑。请为以下章节内容生成一段简洁的摘要（200字以内），涵盖主要剧情发展、角色动态和关键转折点。"),
        HumanMessage(content=chapter_content),
    ]
    response = await _llm.ainvoke(messages)
    return response.content.strip()


async def analyze_foreshadowing_updates(
    chapter_content: str,
    open_foreshadowings: list[dict],
) -> list[dict]:
    """
    分析章节内容，判断哪些伏笔被推进或回收。
    
    Args:
        chapter_content: 章节正文
        open_foreshadowings: 未回收的伏笔列表 [{"id": str, "content": str, "status": str, "priority": int}, ...]
    
    Returns:
        伏笔更新列表: [
            {
                "foreshadowing_id": str,
                "new_status": "IN_PROGRESS" | "RESOLVED",
                "resolution_result": str (仅当 new_status 为 RESOLVED 时)
            },
            ...
        ]
    """
    if not open_foreshadowings:
        return []
    
    foreshadowing_info = "\n".join(
        f"ID: {f['id']}\n内容: {f['content']}\n当前状态: {f['status']}\n优先级: {f['priority']}\n"
        for f in open_foreshadowings
    )
    
    messages = [
        SystemMessage(content=f"""你是一个小说伏笔追踪专家。

当前未回收的伏笔列表：
{foreshadowing_info}

请分析以下章节内容，判断哪些伏笔在本章中被推进或回收：
- 如果伏笔被明确回收（谜底揭晓、问题解决、预言实现等），状态应为 RESOLVED
- 如果伏笔有所推进但未完全回收（有新线索、部分揭示等），状态应为 IN_PROGRESS
- 如果伏笔在本章完全没有涉及，则不输出

对于状态变为 RESOLVED 的伏笔，必须提供 resolution_result（如何回收的描述，100字以内）。
对于状态变为 IN_PROGRESS 的伏笔，不需要 resolution_result。

请以 JSON 数组格式输出，不要包含其他内容。
示例：[
  {{"foreshadowing_id": "uuid-here", "new_status": "RESOLVED", "resolution_result": "主角发现地图指向的宝藏实际上是一个陷阱"}},
  {{"foreshadowing_id": "uuid-here", "new_status": "IN_PROGRESS"}}
]

如果没有伏笔被推进或回收，输出空数组 []"""),
        HumanMessage(content=chapter_content),
    ]
    
    response = await _llm.ainvoke(messages)
    return parse_llm_json(response.content, default=[])


async def extract_new_foreshadowings(
    chapter_content: str,
    outline: str,
    existing_foreshadowings: list[dict],
) -> list[dict]:
    """
    从章节内容中提取新埋下的伏笔。

    Args:
        chapter_content: 章节正文
        outline: 章节大纲（可能包含"伏笔设计"部分）
        existing_foreshadowings: 已有伏笔列表（避免重复）[{"content": str}, ...]

    Returns:
        [{"content": "伏笔描述", "priority": 1-5}, ...]
    """
    existing_part = "\n".join(
        f"- {f['content']}" for f in existing_foreshadowings
    ) if existing_foreshadowings else "（暂无）"

    messages = [
        SystemMessage(content=f"""你是一个小说伏笔分析专家。请从章节内容中识别新埋下的伏笔。

伏笔是指：作者有意埋下的线索、悬念、未解之谜、预示未来发展的暗示等。

已有伏笔（不要重复提取）：
{existing_part}

大纲参考（可能包含计划中的伏笔设计）：
{outline}

请从章节正文中提取**新埋下的伏笔**，要求：
- 必须是在正文中实际体现的（不是大纲中计划但未写入正文的）
- 不要与已有伏笔重复
- 忽略已经在本章回收的伏笔（即当场揭示答案的不算）
- priority: 重要程度 1-5（5为核心伏笔，1为小细节）

请以 JSON 数组格式输出，不要包含其他内容。
示例：[{{"content": "主角在地下室发现了一封未拆封的信，信封上写着陌生人的名字", "priority": 3}}]
如果没有新伏笔，输出空数组 []"""),
        HumanMessage(content=chapter_content),
    ]

    response = await _llm.ainvoke(messages)
    return parse_llm_json(response.content, default=[])
