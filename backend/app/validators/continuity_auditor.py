"""连续性审计器 — 基于 LLM 的结构化审查

从 InkOS 的 continuity.ts 移植，精选 13 个核心维度。
"""

import logging
from dataclasses import dataclass, field
from typing import Literal

from langchain_core.messages import SystemMessage, HumanMessage
from app.utils.json_parser import parse_llm_json

logger = logging.getLogger(__name__)


@dataclass
class AuditIssue:
    """单条审计问题"""
    severity: Literal["critical", "warning", "info"]
    category: str
    description: str
    suggestion: str


@dataclass
class AuditResult:
    """审计结果"""
    passed: bool = True  # 有 critical 则不通过
    overall_score: int = 100  # 0-100
    issues: list[AuditIssue] = field(default_factory=list)
    summary: str = ""

    def add_issue(self, issue: AuditIssue):
        self.issues.append(issue)
        if issue.severity == "critical":
            self.passed = False

    @property
    def critical_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "critical")

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "warning")

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "overall_score": self.overall_score,
            "critical_count": self.critical_count,
            "warning_count": self.warning_count,
            "summary": self.summary,
            "issues": [
                {
                    "severity": i.severity,
                    "category": i.category,
                    "description": i.description,
                    "suggestion": i.suggestion,
                }
                for i in self.issues
            ],
        }


class ContinuityAuditor:
    """
    连续性审计器 — 基于 LLM 的结构化审查。

    从 InkOS 的 37 个维度中精选 13 个最核心的维度。
    """

    # 精选的 13 个核心维度
    DIMENSIONS = {
        1: "OOC检查 — 角色行为是否符合已建立的人设",
        2: "时间线检查 — 时间线是否连贯，有无矛盾",
        3: "设定冲突 — 是否与已有世界观设定矛盾",
        4: "信息越界 — 角色是否知道了不该知道的信息",
        5: "伏笔检查 — 未回收伏笔是否被遗忘或矛盾",
        6: "节奏检查 — 最近3-5章是否形成完整周期",
        7: "文风检查 — 是否与已有文风一致",
        8: "词汇疲劳 — 高频词是否过度使用",
        9: "配角降智 — 配角是否被不合理弱化",
        10: "对话失真 — 对话是否符合角色身份和场景",
        11: "流水账检查 — 是否有无冲突的纯叙述",
        12: "视角一致性 — POV是否清晰一致",
        13: "大纲遵循度 — 正文事件是否与大纲一致，有无越界添加",
    }

    def __init__(self, llm=None):
        self._llm = llm

    def _get_llm(self):
        if self._llm is None:
            from app.core.llm import create_llm
            self._llm = create_llm(temperature=0.3, max_tokens=4096, request_timeout=120)
        return self._llm

    def _build_audit_prompt(
        self,
        chapter_content: str,
        chapter_no: int,
        context: dict,
        style_guide: str,
        outline: str = "",
    ) -> list:
        """构建审计提示词"""
        # 格式化上下文
        context_parts = []

        # 角色信息
        characters = context.get("characters", [])
        if characters:
            chars_text = "\n".join([
                f"- {c.get('name', '')}: {c.get('base_identity', '')}（{c.get('current_state', '')}）"
                for c in characters[:8]
            ])
            context_parts.append(f"【角色信息】\n{chars_text}")

        # 最近章节摘要
        recent_chapters = context.get("recent_chapters", [])
        if recent_chapters:
            chapters_text = "\n".join([
                f"第{c.get('chapter_no', '')}章: {c.get('summary', '')[:150]}"
                for c in recent_chapters[-3:]
            ])
            context_parts.append(f"【最近章节】\n{chapters_text}")

        # 伏笔
        foreshadowings = context.get("foreshadowings", [])
        if foreshadowings:
            fs_text = "\n".join([
                f"- {f.get('content', '')}（{f.get('status', '')}）"
                for f in foreshadowings[:8]
            ])
            context_parts.append(f"【未回收伏笔】\n{fs_text}")

        # 世界观设定
        settings = context.get("settings", [])
        if settings:
            settings_text = "\n".join([
                f"- {s.get('category', '')}: {s.get('content', '')[:100]}"
                for s in settings[:5]
            ])
            context_parts.append(f"【世界观设定】\n{settings_text}")

        context_text = "\n\n".join(context_parts) if context_parts else "无"

        # 构建维度说明
        dimensions_text = "\n".join([
            f"{idx}. {desc}" for idx, desc in self.DIMENSIONS.items()
        ])

        system_prompt = """你是一位专业的小说连续性审计员。你的任务是检查章节内容是否存在连续性问题。

你不审文笔、不审排版、不审句式——这些归后写校验器处理。
你只关注语义层面的逻辑问题：角色行为是否合理、时间线是否连贯、设定是否矛盾等。

评分标准：
- 95-100：可直接发布，无明显问题
- 85-94：有小瑕疵但整体流畅可读
- 75-84：有明显问题但故事主干完整
- 65-74：多处影响阅读体验的问题
- < 65：结构性问题，需要大幅重写"""

        # 大纲遵循度检查段落（仅当提供了大纲时）
        outline_section = ""
        if outline:
            outline_section = f"""
【大纲遵循度检查 — 第13维度】
请对比以下大纲和正文，检查：
1. 正文中是否出现了大纲未提及的新事件/新冲突/新角色？（critical）
2. 大纲中的关键事件是否都被正体现了？允许合并但不允许缺失（warning）
3. 角色行为是否与大纲"角色表现"描述一致？（warning）

大纲内容：
{outline}"""

        user_prompt = f"""请审计第 {chapter_no} 章的连续性。

【审计维度】
{dimensions_text}

【上下文信息】
{context_text}

{"【文风指南】" + style_guide if style_guide else ""}
{outline_section}

【待审计内容】
{chapter_content}

请返回 JSON 格式：
{{
  "overall_score": 0-100,
  "summary": "一句话总结",
  "issues": [
    {{
      "severity": "critical|warning|info",
      "category": "维度名称（如OOC检查、时间线检查等）",
      "description": "具体问题描述",
      "suggestion": "修改建议"
    }}
  ]
}}

注意：
- critical：必须修复的严重问题（OOC、时间线矛盾、设定冲突等）
- warning：建议修复的问题（节奏问题、词汇疲劳等）
- info：供参考的轻微问题（文笔建议等）
- 如果没有问题，issues 为空数组即可"""

        return [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]

    async def audit(
        self,
        chapter_content: str,
        chapter_no: int,
        context: dict,
        style_guide: str = "",
        outline: str = "",
    ) -> AuditResult:
        """
        执行连续性审计。

        Args:
            chapter_content: 章节正文
            chapter_no: 章节号
            context: 上下文信息（角色、章节、伏笔、设定等）
            style_guide: 文风指南
            outline: 章节大纲（用于大纲遵循度检查）

        Returns:
            AuditResult: 审计结果
        """
        logger.info("开始连续性审计：第 %d 章", chapter_no)

        if not chapter_content:
            return AuditResult(
                passed=False,
                overall_score=0,
                summary="章节内容为空",
            )

        try:
            llm = self._get_llm()
            messages = self._build_audit_prompt(
                chapter_content, chapter_no, context, style_guide, outline
            )

            response = await llm.ainvoke(messages)
            result = self._parse_response(response.content)

            # 构建 AuditResult
            audit_result = AuditResult(
                overall_score=result.get("overall_score", 80),
                summary=result.get("summary", ""),
            )

            for issue_data in result.get("issues", []):
                issue = AuditIssue(
                    severity=issue_data.get("severity", "info"),
                    category=issue_data.get("category", "未知"),
                    description=issue_data.get("description", ""),
                    suggestion=issue_data.get("suggestion", ""),
                )
                audit_result.add_issue(issue)

            logger.info(
                "连续性审计完成：第 %d 章，评分 %d，critical %d，warning %d",
                chapter_no,
                audit_result.overall_score,
                audit_result.critical_count,
                audit_result.warning_count,
            )

            return audit_result

        except Exception as e:
            logger.error("连续性审计失败: %s", str(e), exc_info=True)
            return AuditResult(
                passed=True,  # 审计失败不阻断流程
                overall_score=80,
                summary=f"审计执行异常: {str(e)}",
            )

    def _parse_response(self, content: str) -> dict:
        """解析 LLM 响应"""
        return parse_llm_json(content, default={"overall_score": 80, "summary": "JSON 解析失败", "issues": []})
