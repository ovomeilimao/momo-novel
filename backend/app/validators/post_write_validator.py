"""零 LLM 成本的后写校验器

从 InkOS 的 post-write-validator.ts 和 ai-tells.ts 移植为 Python 实现。
所有检测基于纯正则/统计分析，不消耗任何 LLM token。
"""

import re
import math
from dataclasses import dataclass, field
from typing import Literal

# ============================================================
# 数据结构
# ============================================================

@dataclass
class PostWriteViolation:
    """单条违规记录"""
    rule: str           # 规则名称
    severity: Literal["error", "warning"]
    description: str    # 问题描述
    suggestion: str     # 修改建议


@dataclass
class ValidationResult:
    """校验结果"""
    violations: list[PostWriteViolation] = field(default_factory=list)
    passed: bool = True  # 无 error 级别违规则通过
    content_length: int = 0

    def add_violation(self, violation: PostWriteViolation):
        self.violations.append(violation)
        if violation.severity == "error":
            self.passed = False

    @property
    def error_count(self) -> int:
        return sum(1 for v in self.violations if v.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for v in self.violations if v.severity == "warning")

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "content_length": self.content_length,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "violations": [
                {
                    "rule": v.rule,
                    "severity": v.severity,
                    "description": v.description,
                    "suggestion": v.suggestion,
                }
                for v in self.violations
            ],
        }


# ============================================================
# 关键词表（从 InkOS 移植）
# ============================================================

# 转折/惊讶标记词
SURPRISE_MARKERS = ["仿佛", "忽然", "竟然", "猛地", "猛然", "不禁", "宛如"]

# 元叙事/编剧旁白模式
META_NARRATION_PATTERNS = [
    re.compile(r"到(?:这里|这)[，,]?算是"),
    re.compile(r"接下来[，,]?(?:就是|将会|即将)"),
    re.compile(r"(?:后面|之后)[，,]?(?:会|将|还会)"),
    re.compile(r"(?:故事|剧情)(?:发展)?到了"),
    re.compile(r"读者[，,]?(?:可能|应该|也许)"),
    re.compile(r"我们[，,]?(?:可以|不妨|来看)"),
]

# 分析报告术语（禁止出现在正文中）
REPORT_TERMS = [
    "核心动机", "信息边界", "信息落差", "核心风险", "利益最大化",
    "当前处境", "行为约束", "性格过滤", "情绪外化", "锚定效应",
    "沉没成本", "认知共鸣",
]

# 作者说教词
SERMON_WORDS = ["显然", "毋庸置疑", "不言而喻", "众所周知", "不难看出"]

# 全场震惊类集体反应模式
COLLECTIVE_SHOCK_PATTERNS = [
    re.compile(r"全场.*(?:震惊|哗然|沸腾|轰动)"),
    re.compile(r"众人.*(?:惊呼|倒吸|哗然|瞠目)"),
    re.compile(r"所有人.*(?:震惊|愣住|呆住)"),
]

# 套话/模糊词
HEDGE_WORDS = ["似乎", "可能", "或许", "大概", "某种程度上", "一定程度上", "在某种意义上"]

# 公式化转折词
FORMULAIC_TRANSITIONS = ["然而", "不过", "与此同时", "另一方面", "尽管如此", "话虽如此", "但值得注意的是"]

# 章节号指称模式
CHAPTER_REFERENCE_PATTERN = re.compile(r"第\s*\d+\s*章")


# ============================================================
# 检测函数
# ============================================================

def check_banshifu_pattern(content: str) -> PostWriteViolation | None:
    """检测 '不是...而是...' 句式"""
    pattern = re.compile(r"不是[^，。！？\n]{0,30}[，,]?\s*而是")
    matches = pattern.findall(content)
    if matches:
        return PostWriteViolation(
            rule="banshifu_pattern",
            severity="error",
            description=f"发现 {len(matches)} 处'不是...而是...'句式",
            suggestion="改用更自然的表达方式，避免这种公式化对比结构",
        )
    return None


def check_em_dash(content: str) -> PostWriteViolation | None:
    """检测破折号 '——'"""
    count = content.count("——")
    if count > 0:
        return PostWriteViolation(
            rule="em_dash",
            severity="error",
            description=f"发现 {count} 处破折号'——'",
            suggestion="用逗号、句号或省略号替代破折号",
        )
    return None


def check_surprise_markers(content: str) -> PostWriteViolation | None:
    """转折/惊讶标记词密度检测（每3000字最多1次）"""
    total_count = 0
    for word in SURPRISE_MARKERS:
        total_count += content.count(word)

    content_length = len(content)
    if content_length == 0:
        return None

    threshold = max(1, content_length // 3000)
    if total_count > threshold:
        return PostWriteViolation(
            rule="surprise_markers",
            severity="warning",
            description=f"转折/惊讶标记词出现 {total_count} 次（阈值：每3000字{threshold}次）",
            suggestion=f"减少使用：{', '.join(SURPRISE_MARKERS)}",
        )
    return None


def check_fatigue_words(content: str, fatigue_words: list[str]) -> list[PostWriteViolation]:
    """高疲劳词检测（单章每词最多1次）"""
    violations = []
    for word in fatigue_words:
        count = content.count(word)
        if count > 1:
            violations.append(PostWriteViolation(
                rule="fatigue_word",
                severity="warning",
                description=f"'{word}' 出现 {count} 次，单章建议不超过1次",
                suggestion=f"替换或删除多余的 '{word}'",
            ))
    return violations


def check_meta_narration(content: str) -> PostWriteViolation | None:
    """元叙事/编剧旁白检测"""
    matches = []
    for pattern in META_NARRATION_PATTERNS:
        found = pattern.findall(content)
        if found:
            matches.extend(found)

    if matches:
        return PostWriteViolation(
            rule="meta_narration",
            severity="warning",
            description=f"发现 {len(matches)} 处元叙事/编剧旁白",
            suggestion="删除叙述者对故事结构的评论，让角色行为说话",
        )
    return None


def check_report_terms(content: str) -> PostWriteViolation | None:
    """分析报告术语检测"""
    found_terms = []
    for term in REPORT_TERMS:
        if term in content:
            found_terms.append(term)

    if found_terms:
        return PostWriteViolation(
            rule="report_terms",
            severity="error",
            description=f"正文包含分析报告术语：{', '.join(found_terms)}",
            suggestion="删除这些术语，用具体的行为和细节替代抽象分析",
        )
    return None


def check_sermon_words(content: str) -> PostWriteViolation | None:
    """作者说教词检测"""
    found_words = []
    for word in SERMON_WORDS:
        if word in content:
            found_words.append(word)

    if found_words:
        return PostWriteViolation(
            rule="sermon_words",
            severity="warning",
            description=f"正文包含说教词：{', '.join(found_words)}",
            suggestion="删除说教词，让事实和行动自己说话",
        )
    return None


def check_collective_shock(content: str) -> PostWriteViolation | None:
    """全场震惊类集体反应检测"""
    matches = []
    for pattern in COLLECTIVE_SHOCK_PATTERNS:
        found = pattern.findall(content)
        if found:
            matches.extend(found)

    if matches:
        return PostWriteViolation(
            rule="collective_shock",
            severity="warning",
            description=f"发现 {len(matches)} 处集体震惊反应",
            suggestion="聚焦个体反应而非集体反应，避免'全场震惊'式描写",
        )
    return None


def check_consecutive_le(content: str) -> PostWriteViolation | None:
    """连续'了'字检测（6句以上连续含'了'）"""
    sentences = re.split(r"[。！？]", content)
    sentences = [s.strip() for s in sentences if s.strip()]

    max_consecutive = 0
    current_consecutive = 0

    for sentence in sentences:
        if "了" in sentence:
            current_consecutive += 1
            max_consecutive = max(max_consecutive, current_consecutive)
        else:
            current_consecutive = 0

    if max_consecutive >= 6:
        return PostWriteViolation(
            rule="consecutive_le",
            severity="warning",
            description=f"连续 {max_consecutive} 句包含'了'字",
            suggestion="减少'了'字的使用，用其他时态标记替代",
        )
    return None


def check_paragraph_length(content: str) -> list[PostWriteViolation]:
    """段落长度检测：过长(>300字)、过碎(<35字)、连续短段"""
    violations = []
    paragraphs = [p.strip() for p in content.split("\n") if p.strip()]

    if not paragraphs:
        return violations

    # 检测过长段落（>300字，>=2个）
    long_paragraphs = [p for p in paragraphs if len(p) > 300]
    if len(long_paragraphs) >= 2:
        violations.append(PostWriteViolation(
            rule="paragraph_too_long",
            severity="warning",
            description=f"发现 {len(long_paragraphs)} 个超过300字的段落",
            suggestion="将长段落拆分为更小的段落，提升可读性",
        ))

    # 检测过碎段落（<35字比例>60%）
    short_paragraphs = [p for p in paragraphs if len(p) < 35]
    narrative_paragraphs = [p for p in paragraphs if not _is_dialogue_paragraph(p)]
    if narrative_paragraphs:
        short_ratio = len(short_paragraphs) / len(narrative_paragraphs)
        if short_ratio > 0.6:
            violations.append(PostWriteViolation(
                rule="paragraph_too_fragmented",
                severity="warning",
                description=f"短段落比例 {short_ratio:.0%}（阈值：60%）",
                suggestion="合并相关短段落，避免碎片化叙述",
            ))

    # 检测连续短段（>=3个）
    max_consecutive_short = 0
    current_consecutive = 0
    for p in paragraphs:
        if len(p) < 35:
            current_consecutive += 1
            max_consecutive_short = max(max_consecutive_short, current_consecutive)
        else:
            current_consecutive = 0

    if max_consecutive_short >= 3:
        violations.append(PostWriteViolation(
            rule="consecutive_short_paragraphs",
            severity="warning",
            description=f"连续 {max_consecutive_short} 个短段落（<35字）",
            suggestion="合并连续的短段落，或扩展段落内容",
        ))

    return violations


def check_chapter_reference(content: str) -> PostWriteViolation | None:
    """正文中出现章节号指称"""
    matches = CHAPTER_REFERENCE_PATTERN.findall(content)
    if matches:
        return PostWriteViolation(
            rule="chapter_reference",
            severity="error",
            description=f"正文中出现章节号指称：{', '.join(matches[:3])}",
            suggestion="删除正文中对章节号的引用",
        )
    return None


def check_hedge_words(content: str) -> PostWriteViolation | None:
    """套话/模糊词密度检测（>3次/千字）"""
    total_count = 0
    for word in HEDGE_WORDS:
        total_count += content.count(word)

    content_length = len(content)
    if content_length == 0:
        return None

    density = total_count / (content_length / 1000)
    if density > 3:
        return PostWriteViolation(
            rule="hedge_words",
            severity="warning",
            description=f"套话/模糊词密度 {density:.1f} 次/千字（阈值：3次/千字）",
            suggestion=f"减少使用：{', '.join(HEDGE_WORDS)}",
        )
    return None


def check_formulaic_transitions(content: str) -> PostWriteViolation | None:
    """公式化转折词重复检测（同一词>=3次）"""
    repeated_words = []
    for word in FORMULAIC_TRANSITIONS:
        count = content.count(word)
        if count >= 3:
            repeated_words.append(f"{word}({count}次)")

    if repeated_words:
        return PostWriteViolation(
            rule="formulaic_transitions",
            severity="warning",
            description=f"公式化转折词重复：{', '.join(repeated_words)}",
            suggestion="减少使用公式化转折词，用更自然的过渡方式",
        )
    return None


def check_list_structure(content: str) -> PostWriteViolation | None:
    """列表式结构检测（连续3+句相同开头）"""
    sentences = re.split(r"[。！？]", content)
    sentences = [s.strip() for s in sentences if s.strip() and len(s) >= 2]

    if len(sentences) < 3:
        return None

    # 取每句前2个字符作为前缀
    prefixes = [s[:2] for s in sentences]

    # 检测连续相同前缀
    max_consecutive = 1
    current_consecutive = 1
    for i in range(1, len(prefixes)):
        if prefixes[i] == prefixes[i - 1]:
            current_consecutive += 1
            max_consecutive = max(max_consecutive, current_consecutive)
        else:
            current_consecutive = 1

    if max_consecutive >= 3:
        return PostWriteViolation(
            rule="list_structure",
            severity="warning",
            description=f"检测到列表式结构（连续 {max_consecutive} 句相同开头）",
            suggestion="打散句子结构，避免连续相同句式",
        )
    return None


def check_paragraph_uniformity(content: str) -> PostWriteViolation | None:
    """段落均匀性检测（变异系数 CV < 0.15 触发警告）"""
    paragraphs = [p.strip() for p in content.split("\n") if p.strip()]
    narrative_paragraphs = [p for p in paragraphs if not _is_dialogue_paragraph(p)]

    if len(narrative_paragraphs) < 3:
        return None

    lengths = [len(p) for p in narrative_paragraphs]
    mean = sum(lengths) / len(lengths)
    if mean == 0:
        return None

    variance = sum((l - mean) ** 2 for l in lengths) / len(lengths)
    std_dev = math.sqrt(variance)
    cv = std_dev / mean

    if cv < 0.15:
        return PostWriteViolation(
            rule="paragraph_uniformity",
            severity="warning",
            description=f"段落长度过于均匀（变异系数 CV={cv:.3f}，阈值：0.15）",
            suggestion="让段落长短交错，打破AI生成的均匀节奏",
        )
    return None


# ============================================================
# 辅助函数
# ============================================================

def _is_dialogue_paragraph(paragraph: str) -> bool:
    """判断是否为对话段落（以引号开头）"""
    stripped = paragraph.lstrip()
    return stripped.startswith('"') or stripped.startswith('"') or stripped.startswith("'")


# ============================================================
# 主函数
# ============================================================

def validate_post_write(
    content: str,
    fatigue_words: list[str] | None = None,
    prohibitions: list[str] | None = None,
) -> ValidationResult:
    """
    零 LLM 成本的后写校验，纯规则/正则分析。

    Args:
        content: 章节正文
        fatigue_words: 高疲劳词列表（可选）
        prohibitions: 本书禁忌词列表（可选）

    Returns:
        ValidationResult: 校验结果
    """
    result = ValidationResult(content_length=len(content))

    # 1. "不是...而是..." 句式
    v = check_banshifu_pattern(content)
    if v:
        result.add_violation(v)

    # 2. 破折号
    v = check_em_dash(content)
    if v:
        result.add_violation(v)

    # 3. 转折/惊讶标记词
    v = check_surprise_markers(content)
    if v:
        result.add_violation(v)

    # 4. 高疲劳词
    if fatigue_words:
        violations = check_fatigue_words(content, fatigue_words)
        for v in violations:
            result.add_violation(v)

    # 5. 元叙事/编剧旁白
    v = check_meta_narration(content)
    if v:
        result.add_violation(v)

    # 6. 分析报告术语
    v = check_report_terms(content)
    if v:
        result.add_violation(v)

    # 7. 作者说教词
    v = check_sermon_words(content)
    if v:
        result.add_violation(v)

    # 8. 全场震惊类集体反应
    v = check_collective_shock(content)
    if v:
        result.add_violation(v)

    # 9. 连续"了"字
    v = check_consecutive_le(content)
    if v:
        result.add_violation(v)

    # 10. 段落长度
    violations = check_paragraph_length(content)
    for v in violations:
        result.add_violation(v)

    # 11. 章节号指称
    v = check_chapter_reference(content)
    if v:
        result.add_violation(v)

    # 12. 套话/模糊词
    v = check_hedge_words(content)
    if v:
        result.add_violation(v)

    # 13. 公式化转折词重复
    v = check_formulaic_transitions(content)
    if v:
        result.add_violation(v)

    # 14. 列表式结构
    v = check_list_structure(content)
    if v:
        result.add_violation(v)

    # 15. 段落均匀性
    v = check_paragraph_uniformity(content)
    if v:
        result.add_violation(v)

    # 16. 本书禁忌词（可选）
    if prohibitions:
        for term in prohibitions:
            if term in content:
                result.add_violation(PostWriteViolation(
                    rule="book_prohibition",
                    severity="error",
                    description=f"包含本书禁忌词：'{term}'",
                    suggestion=f"删除或替换禁忌词 '{term}'",
                ))

    return result
