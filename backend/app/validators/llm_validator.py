"""LLM 后写校验器 — 单次调用完成校验 + 修复

替代原来的 16 条正则规则 + humanize 两步流程。
一次 LLM 调用输出：violations（问题列表）+ fixed_content（修复后全文）+ summary（改动总结）。
"""

import json
import logging
from dataclasses import dataclass, field
from typing import Literal

from langchain_core.messages import SystemMessage, HumanMessage
from app.core.llm import create_llm
from app.utils.json_parser import parse_llm_json

logger = logging.getLogger(__name__)

_llm = create_llm(temperature=0.4, max_tokens=8192, request_timeout=120)


# ============================================================
# 数据结构
# ============================================================


@dataclass
class LLMValidationViolation:
    """单条违规记录"""
    rule: str
    severity: Literal["error", "warning"]
    description: str
    suggestion: str
    location: str = ""


@dataclass
class LLMValidationResult:
    """LLM 校验+修复结果"""
    violations: list[LLMValidationViolation] = field(default_factory=list)
    passed: bool = True
    fixed_content: str = ""
    original_word_count: int = 0
    fixed_word_count: int = 0
    summary: str = ""

    @property
    def error_count(self) -> int:
        return sum(1 for v in self.violations if v.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for v in self.violations if v.severity == "warning")

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "original_word_count": self.original_word_count,
            "fixed_word_count": self.fixed_word_count,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "summary": self.summary,
            "violations": [
                {
                    "rule": v.rule,
                    "severity": v.severity,
                    "description": v.description,
                    "suggestion": v.suggestion,
                    "location": v.location,
                }
                for v in self.violations
            ],
        }


# ============================================================
# Prompt
# ============================================================


def _build_system_prompt(prohibitions: list[str] | None = None) -> str:
    prohibition_text = ""
    if prohibitions:
        prohibition_text = "\n\n## Category 5: Book-Specific Prohibited Words\n" + "\n".join(
            f"- {w}" for w in prohibitions
        )

    return f"""你是一位专业的中文小说质量编辑。你的任务是：
1. 检测文本中的 AI 生成痕迹和质量问题
2. 生成修复版本，消除这些问题，同时保留所有故事内容

你需要检查以下 5 类问题：

## Category 1: 套路化语言模式
- "不是X，而是Y" 对比句式 → 改用更自然的表达
- 破折号"——" → 用逗号、句号或省略号替代
- 公式化转折词重复 3+ 次：然而、不过、与此同时、另一方面、尽管如此
- 排比式开头：连续 3+ 句以相同的两字开头

## Category 2: AI 词汇（禁止出现在小说正文中）
- 分析报告术语：核心动机、信息边界、信息落差、核心风险、利益最大化、当前处境、行为约束、性格过滤、情绪外化、锚定效应、沉没成本、认知共鸣
- 说教词：显然、毋庸置疑、不言而喻、众所周知、不难看出
- 模糊词过多（每千字>3次）：似乎、可能、或许、大概、某种程度上、一定程度上

## Category 3: 叙事问题
- 元叙事：作者评论故事结构（"到这里算是..."、"接下来就是..."、"读者可能..."）
- 集体震惊："全场震惊"、"众人惊呼"、"所有人愣住" → 聚焦个体反应
- 正文中出现章节号引用（"第X章"）

## Category 4: 节奏与密度
- 惊讶标记词密度过高（仿佛、忽然、竟然、猛地、猛然、不禁、宛如）：每3000字最多1次
- 连续"了"字：6+ 句连续含"了"
- 段落长度：超过300字的段落不超过2个；短段落(<35字)比例<60%
- 段落均匀性：叙事段落应长短交错，不要过于均匀
{prohibition_text}"""


_USER_PROMPT_TEMPLATE = """请校验并修复以下章节正文。

## 章节大纲（用于校验内容忠实度）
{outline}

## 章节正文
{content}

## 修复要求
1. 保留所有剧情事件、角色行为、对话含义和故事连贯性
2. 字数必须在原文的 ±10% 以内（原文 {original_wc} 字）
3. 不得添加新事件、新角色、新转折
4. 不得改变角色行为或性格
5. 只修复上述 System Prompt 中列出的 AI 痕迹问题
6. 保持相同的叙事风格和语调

请以 JSON 格式返回，不要包含其他内容：
{{
  "violations": [
    {{
      "rule": "规则名称",
      "severity": "error 或 warning",
      "description": "发现了什么问题",
      "suggestion": "如何修复的",
      "location": "大概位置，如第3段或引用片段"
    }}
  ],
  "fixed_content": "完整的修复后章节正文",
  "summary": "一行总结所有修改"
}}

如果没有发现问题，violations 为空数组，fixed_content 与原文相同。"""


# ============================================================
# 校验器
# ============================================================


class LLMValidator:
    """LLM 后写校验器"""

    async def validate_and_fix(
        self,
        content: str,
        chapter_no: int,
        outline: str = "",
        prohibitions: list[str] | None = None,
    ) -> LLMValidationResult:
        """
        单次 LLM 调用：校验 + 修复。

        Args:
            content: 章节正文
            chapter_no: 章节号
            outline: 章节大纲
            prohibitions: 自定义禁词列表

        Returns:
            LLMValidationResult 包含 violations、fixed_content、summary
        """
        system_prompt = _build_system_prompt(prohibitions)
        user_prompt = _USER_PROMPT_TEMPLATE.format(
            outline=outline or "（未提供大纲）",
            content=content,
            original_wc=len(content),
        )

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]

        try:
            response = await _llm.ainvoke(messages)
            return self._parse_response(response.content, content)
        except Exception as e:
            logger.error("LLM validator call failed: %s", e, exc_info=True)
            return self._fallback_result(content, f"LLM 校验器调用失败: {e}")

    def _parse_response(self, raw: str, original_content: str) -> LLMValidationResult:
        """解析 LLM 返回的 JSON"""
        parsed = parse_llm_json(raw, default=None)

        if not parsed or not isinstance(parsed, dict):
            logger.warning("LLM validator JSON 解析失败，使用原文回退")
            return self._fallback_result(original_content, "LLM 返回格式解析失败")

        # 提取 violations
        violations = []
        for v in parsed.get("violations", []):
            if not isinstance(v, dict):
                continue
            violations.append(LLMValidationViolation(
                rule=v.get("rule", "unknown"),
                severity=v.get("severity", "warning"),
                description=v.get("description", ""),
                suggestion=v.get("suggestion", ""),
                location=v.get("location", ""),
            ))

        # 提取 fixed_content
        fixed_content = parsed.get("fixed_content", "")
        if not fixed_content or len(fixed_content) < len(original_content) * 0.5:
            # 内容过短，可能是截断，回退到原文
            logger.warning("fixed_content 过短（%d vs %d），回退到原文",
                           len(fixed_content), len(original_content))
            fixed_content = original_content

        has_error = any(v.severity == "error" for v in violations)

        return LLMValidationResult(
            violations=violations,
            passed=not has_error,
            fixed_content=fixed_content,
            original_word_count=len(original_content),
            fixed_word_count=len(fixed_content),
            summary=parsed.get("summary", ""),
        )

    @staticmethod
    def _fallback_result(content: str, error_msg: str) -> LLMValidationResult:
        """解析失败时的回退结果：原文 + 一条错误记录"""
        return LLMValidationResult(
            violations=[LLMValidationViolation(
                rule="validator_error",
                severity="warning",
                description=error_msg,
                suggestion="需要人工审核",
            )],
            passed=True,  # 不阻塞流程
            fixed_content=content,
            original_word_count=len(content),
            fixed_word_count=len(content),
            summary="校验器异常，原文未修改",
        )
