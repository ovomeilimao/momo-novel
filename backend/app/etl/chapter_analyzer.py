"""
章节内容分析 Agent

使用 LLM 分析章节内容，提取：
- 章节摘要
- 关键事件
- 角色信息
- 伏笔线索
"""

import logging
from dataclasses import dataclass, field
from typing import Optional

from langchain_core.messages import SystemMessage, HumanMessage
from app.core.llm import create_llm
from app.utils.json_parser import parse_llm_json

logger = logging.getLogger(__name__)


@dataclass
class EventInfo:
    """事件信息"""
    summary: str              # 事件摘要
    impact_level: int = 0     # 影响等级 (0-5)


@dataclass
class CharacterInfo:
    """角色信息"""
    name: str                 # 角色名称
    identity: str             # 角色身份/背景
    current_state: str        # 当前状态
    is_new: bool = True       # 是否是新角色


@dataclass
class ForeshadowingInfo:
    """伏笔信息"""
    content: str              # 伏笔内容
    status: str = "PLANTED"   # 状态: PLANTED, IN_PROGRESS, RESOLVED
    priority: int = 0         # 优先级 (0-5)


@dataclass
class ChapterAnalysis:
    """章节分析结果"""
    title: str                           # 章节标题
    summary: str                         # 章节摘要
    events: list[EventInfo] = field(default_factory=list)         # 关键事件
    characters: list[CharacterInfo] = field(default_factory=list)  # 角色信息
    foreshadowings: list[ForeshadowingInfo] = field(default_factory=list)  # 伏笔


class ChapterAnalyzer:
    """章节内容分析器"""

    def __init__(self):
        self.llm = create_llm(temperature=0.3, max_tokens=4096)

    async def analyze(
        self,
        chapter_no: int,
        content: str,
        previous_context: str = "",
    ) -> ChapterAnalysis:
        """
        分析章节内容

        Args:
            chapter_no: 章节号
            content: 章节内容
            previous_context: 前文上下文（可选）

        Returns:
            章节分析结果
        """
        logger.info(f"开始分析第 {chapter_no} 章...")

        # 构建 prompt
        messages = self._build_messages(chapter_no, content, previous_context)

        # 调用 LLM
        response = await self.llm.ainvoke(messages)
        result_text = response.content.strip()

        # 解析结果
        analysis = self._parse_result(chapter_no, result_text)

        logger.info(f"第 {chapter_no} 章分析完成: {len(analysis.events)} 个事件, {len(analysis.characters)} 个角色, {len(analysis.foreshadowings)} 个伏笔")
        return analysis

    def _build_messages(
        self,
        chapter_no: int,
        content: str,
        previous_context: str,
    ) -> list:
        """构建 LLM 消息"""

        context_part = f"\n\n【前文上下文】\n{previous_context}" if previous_context else ""

        system_prompt = f"""你是一位专业的文学分析师，擅长分析小说章节内容。请仔细阅读提供的章节内容，并按照以下要求进行分析。

【分析任务】

1. **章节标题**：如果原文有标题则提取，否则根据内容概括一个简短的标题（10字以内）

2. **章节摘要**：用 100-200 字概括本章的主要情节，包括：
   - 主要事件
   - 角色行动
   - 情节转折

3. **关键事件**：提取本章 3-5 个关键事件，每个事件包括：
   - summary: 事件描述（50字以内）
   - impact_level: 影响等级（0-5）
     - 0: 日常琐事
     - 1: 轻微情节推进
     - 2: 一般情节发展
     - 3: 重要情节转折
     - 4: 关键剧情节点
     - 5: 重大转折/高潮

4. **角色信息**：提取本章出现的所有重要角色，每个角色包括：
   - name: 角色名称
   - identity: 角色身份/背景（50字以内）
   - current_state: 角色在本章的状态（50字以内）
   - is_new: 是否是新出场角色（true/false）

5. **伏笔线索**：提取本章埋设或推进的伏笔，每个伏笔包括：
   - content: 伏笔内容描述（50字以内）
   - status: 状态（PLANTED=新埋设, IN_PROGRESS=推进中, RESOLVED=已回收）
   - priority: 重要程度（0-5）

【输出格式】

请严格按照以下 JSON 格式输出，不要添加任何其他内容：

```json
{{
  "title": "章节标题",
  "summary": "章节摘要",
  "events": [
    {{"summary": "事件描述", "impact_level": 3}},
    ...
  ],
  "characters": [
    {{"name": "角色名", "identity": "身份", "current_state": "状态", "is_new": true}},
    ...
  ],
  "foreshadowings": [
    {{"content": "伏笔内容", "status": "PLANTED", "priority": 2}},
    ...
  ]
}}
```{context_part}"""

        human_prompt = f"""请分析以下章节内容：

【第 {chapter_no} 章】

{content}

请按照要求输出 JSON 格式的分析结果。"""

        return [
            SystemMessage(content=system_prompt),
            HumanMessage(content=human_prompt),
        ]

    def _parse_result(self, chapter_no: int, result_text: str) -> ChapterAnalysis:
        """解析 LLM 返回的结果"""
        default = ChapterAnalysis(
            title=f"第{chapter_no}章",
            summary="分析失败，请重试",
        )

        data = parse_llm_json(result_text)
        if not data:
            logger.error("JSON 解析失败，原始文本: %s", result_text[:500])
            return default

        # 解析事件
        events = []
        for event_data in data.get("events", []):
            events.append(EventInfo(
                summary=event_data.get("summary", ""),
                impact_level=event_data.get("impact_level", 0),
            ))

        # 解析角色
        characters = []
        for char_data in data.get("characters", []):
            characters.append(CharacterInfo(
                name=char_data.get("name", ""),
                identity=char_data.get("identity", ""),
                current_state=char_data.get("current_state", ""),
                is_new=char_data.get("is_new", True),
            ))

        # 解析伏笔
        foreshadowings = []
        for fs_data in data.get("foreshadowings", []):
            foreshadowings.append(ForeshadowingInfo(
                content=fs_data.get("content", ""),
                status=fs_data.get("status", "PLANTED"),
                priority=fs_data.get("priority", 0),
            ))

        return ChapterAnalysis(
            title=data.get("title", f"第{chapter_no}章"),
            summary=data.get("summary", ""),
            events=events,
            characters=characters,
            foreshadowings=foreshadowings,
        )


async def analyze_chapter(
    chapter_no: int,
    content: str,
    previous_context: str = "",
) -> ChapterAnalysis:
    """
    便捷函数：分析章节内容

    Args:
        chapter_no: 章节号
        content: 章节内容
        previous_context: 前文上下文

    Returns:
        章节分析结果
    """
    analyzer = ChapterAnalyzer()
    return await analyzer.analyze(chapter_no, content, previous_context)
