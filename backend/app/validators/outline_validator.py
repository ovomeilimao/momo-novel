"""大纲结构校验器 — 零 LLM 成本"""

import logging
import re

logger = logging.getLogger(__name__)


def validate_outline(outline: str) -> tuple[bool, list[str]]:
    """
    校验大纲的结构完整性。

    检查项（纯正则/字符串匹配，零 LLM 成本）：
    1. 长度不能太短
    2. 必须包含关键段落标题
    3. 关键事件数量
    4. 不能有占位符

    Args:
        outline: 大纲 markdown 文本

    Returns:
        (passed, issues): passed=True 表示通过，issues 为问题列表
    """
    issues = []

    if not outline or not outline.strip():
        return (False, ["大纲为空"])

    text = outline.strip()

    # 1. 长度检查：<100 字说明太笼统，writer 不得不自行添加内容
    if len(text) < 100:
        issues.append("大纲过短（不足100字），内容过于笼统，writer 将被迫自行补充")

    # 2. 必须包含的结构段落
    required_sections = ["剧情大纲", "关键事件"]
    for section in required_sections:
        if section not in text:
            issues.append(f"缺少「{section}」段落")

    # 3. 关键事件数量：粗略计数（以"事件"关键词或编号列表）
    #    大纲中通常写"关键事件"后跟编号列表
    event_section_match = re.search(r"关键事件.*?(?=\n##|\Z)", text, re.DOTALL)
    if event_section_match:
        event_section = event_section_match.group()
        # 计数编号列表项（1. 2. 3. 或 - 开头的行）
        numbered = len(re.findall(r"^\s*[\d]+[.、]", event_section, re.MULTILINE))
        bulleted = len(re.findall(r"^\s*[-·]", event_section, re.MULTILINE))
        event_count = numbered + bulleted
        if event_count < 2:
            issues.append(f"关键事件仅 {event_count} 个（建议至少 2 个），writer 将被迫自行添加内容")

    # 4. 占位符检查
    placeholders = ["待定", "TBD", "TODO", "待补充", "（略）", "此处补充"]
    for ph in placeholders:
        if ph in text:
            issues.append(f"大纲包含占位符「{ph}」，未完成")

    passed = len(issues) == 0
    if not passed:
        logger.warning("大纲校验未通过: %s", issues)

    return (passed, issues)
