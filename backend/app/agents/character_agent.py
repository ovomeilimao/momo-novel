"""
角色管理 Agent — 负责：
- 检索相关角色
- 更新角色状态
- 保证角色一致性
"""

import logging
from langchain_core.messages import SystemMessage, HumanMessage
from app.core.llm import create_llm
from app.utils.json_parser import parse_llm_json

logger = logging.getLogger(__name__)
_llm = create_llm(temperature=0.3)


async def update_character_states(
    chapter_content: str,
    characters: list[dict],
) -> list[dict]:
    """
    分析章节内容，更新涉及角色的状态和身份。

    返回: [{"name": "角色名", "new_state": "更新后的状态", "identity_changed": true/false, "new_identity": "新身份（如有）"}, ...]
    """
    char_info = "\n".join(
        f"- {c['name']}：身份={c.get('base_identity', '未知')}，当前状态={c['current_state']}"
        for c in characters
    )
    messages = [
        SystemMessage(content=f"""你是一个小说角色状态追踪专家。

当前已知角色信息：
{char_info}

请分析以下章节内容，确定哪些角色发生了变化。需要关注两类变化：

1. **状态变化**（常见）：位置、情绪、关系、修为、处境等的改变
2. **身份变化**（罕见但重要）：
   - 揭示真实身份（如：原来他是魔教卧底）
   - 身份升级/转变（如：从普通弟子晋升为长老）
   - 重要关系确立（如：成为师徒、结为夫妻）
   - 身份认知被推翻（如：发现师父其实是仇人）

注意：普通的状态变化（受伤、战斗、对话等）不算身份变化。
只有涉及角色本质定义的改变才标记为 identity_changed。

请以 JSON 数组格式输出，不要包含其他内容。
示例：
[
  {{"name": "张三", "new_state": "与李四激战后重伤，被神秘人救走", "identity_changed": false, "new_identity": ""}},
  {{"name": "李四", "new_state": "揭露了张三的真实身份", "identity_changed": true, "new_identity": "魔教潜伏在正道联盟的卧底，真实身份是魔教少主"}}
]
如果没有角色变化，输出空数组 []"""),
        HumanMessage(content=chapter_content),
    ]
    response = await _llm.ainvoke(messages)
    return parse_llm_json(response.content, default=[])


async def extract_new_characters(
    chapter_content: str,
    characters: list[dict],
) -> list[dict]:
    """
    从章节内容中提取新出现的角色。

    Args:
        chapter_content: 章节正文
        characters: 已有角色完整列表（含 name + base_identity）

    Returns:
        [{"name": "角色名", "base_identity": "基本身份描述", "current_state": "当前状态"}, ...]
    """
    if characters:
        existing_lines = [
            f"- {c['name']}（{c.get('base_identity', '')}）"
            for c in characters
        ]
        existing_part = "\n".join(existing_lines)
    else:
        existing_part = "（暂无）"

    messages = [
        SystemMessage(content=f"""你是一个小说角色识别专家。请从章节内容中提取所有有名字的角色。

【已有角色 — 严禁重复提取】
以下是已录入系统的角色。如果章节中出现的人物与以下任一角色是同一个人（包括昵称、别称、简称、全名变体），绝对不要提取。
{existing_part}

判断是否为同一人的方法：
- 真名与昵称/别称的关系（如"张三"与"张三哥""小三子"）
- 身份描述高度重叠（如已有"城主府管家老周"，章节中出现"周管家"→同一人）
- 上下文推断（如已有"李师师"，章节中"那女子""师师姑娘"→同一人）

请仅提取**确定是新角色**的人物：
1. 不在上述已有角色列表中
2. 有实际戏份或对话（非路人）
3. 有名字或明确的称呼

请以 JSON 数组格式输出，不要包含其他内容。
示例：[{{"name": "角色名", "base_identity": "角色的基本身份（如：主角的青梅竹马、城主府管家等）", "current_state": "角色在本章结束时的状态"}}]
如果没有新角色，输出空数组 []"""),
        HumanMessage(content=chapter_content),
    ]
    response = await _llm.ainvoke(messages)
    return parse_llm_json(response.content, default=[])
