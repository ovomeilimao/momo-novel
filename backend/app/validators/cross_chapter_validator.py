"""跨章重复短语检测

从 InkOS 的 post-write-validator.ts 移植。
使用 6 字 ngram 检测跨章重复短语。
"""

import re
from collections import Counter

from app.validators.post_write_validator import PostWriteViolation


def _extract_chinese_ngrams(text: str, n: int = 6) -> list[str]:
    """提取纯中文 ngram"""
    # 只保留中文字符
    chinese_chars = re.sub(r"[^\u4e00-\u9fff]", "", text)
    if len(chinese_chars) < n:
        return []
    return [chinese_chars[i : i + n] for i in range(len(chinese_chars) - n + 1)]


def detect_cross_chapter_repetition(
    current_content: str,
    recent_chapters_content: str,
    ngram_size: int = 6,
    min_intra_repeat: int = 2,
    min_cross_repeat: int = 3,
) -> list[PostWriteViolation]:
    """
    跨章重复短语检测。

    Args:
        current_content: 当前章节内容
        recent_chapters_content: 近期章节内容（合并文本）
        ngram_size: ngram 长度（默认6字）
        min_intra_repeat: 当前章内重复阈值（默认>=2次）
        min_cross_repeat: 跨章重复阈值（默认>=3个）

    Returns:
        list[PostWriteViolation]: 违规列表
    """
    violations = []

    if not current_content or not recent_chapters_content:
        return violations

    # 提取当前章的 ngram
    current_ngrams = _extract_chinese_ngrams(current_content, ngram_size)
    if not current_ngrams:
        return violations

    # 统计当前章内出现 >= min_intra_repeat 次的 ngram
    current_counter = Counter(current_ngrams)
    frequent_in_current = {
        ngram for ngram, count in current_counter.items()
        if count >= min_intra_repeat
    }

    if not frequent_in_current:
        return violations

    # 提取近期章节的 ngram
    recent_ngrams = set(_extract_chinese_ngrams(recent_chapters_content, ngram_size))

    # 找出跨章重复的 ngram
    cross_repeats = frequent_in_current & recent_ngrams

    if len(cross_repeats) >= min_cross_repeat:
        # 找出具体的重复短语（尝试扩展为有意义的短语）
        repeat_phrases = _extract_meaningful_phrases(
            current_content, cross_repeats, ngram_size
        )

        violations.append(PostWriteViolation(
            rule="cross_chapter_repetition",
            severity="warning",
            description=f"发现 {len(cross_repeats)} 个跨章重复短语",
            suggestion=f"避免重复使用：{', '.join(repeat_phrases[:5])}",
        ))

    return violations


def _extract_meaningful_phrases(
    content: str, ngrams: set[str], ngram_size: int
) -> list[str]:
    """尝试从 ngram 扩展为有意义的短语"""
    phrases = []

    for ngram in list(ngrams)[:10]:  # 最多处理10个
        # 在原文中找到 ngram 的位置
        idx = content.find(ngram)
        if idx == -1:
            continue

        # 向前后扩展，找到标点符号边界
        start = idx
        end = idx + ngram_size

        # 向前扩展
        while start > 0 and content[start - 1] not in "，。！？、；：""''（）【】\n":
            start -= 1

        # 向后扩展
        while end < len(content) and content[end] not in "，。！？、；：""''（）【】\n":
            end += 1

        phrase = content[start:end]
        if len(phrase) >= ngram_size:
            phrases.append(phrase)

    # 去重并排序
    unique_phrases = list(set(phrases))
    unique_phrases.sort(key=len, reverse=True)

    return unique_phrases[:5]
