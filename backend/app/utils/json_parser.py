"""统一的 LLM JSON 解析工具

从 LLM 输出中提取 JSON，处理 markdown 围栏、多余文本等常见情况。
"""

import json
import re
import logging

logger = logging.getLogger(__name__)


def parse_llm_json(content: str, default=None):
    """
    从 LLM 输出中提取并解析 JSON。

    处理以下情况：
    1. markdown 围栏包裹的 JSON（```json ... ```）
    2. 裸 JSON 对象/数组
    3. JSON 混在其他文本中（提取第一个 { 到最后一个 }，或第一个 [ 到最后一个 ]）

    Args:
        content: LLM 原始输出
        default: 解析失败时的返回值（None 表示返回空字典/空列表，取决于内容类型）

    Returns:
        解析后的 Python 对象，失败时返回 default
    """
    if not content:
        return default if default is not None else {}

    text = content.strip()

    # 1. 尝试直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 2. 提取 markdown 围栏中的 JSON
    match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            pass

    # 3. 提取第一个 { 到最后一个 }（对象），或第一个 [ 到最后一个 ]（数组）
    obj_start, obj_end = text.find('{'), text.rfind('}')
    arr_start, arr_end = text.find('['), text.rfind(']')

    candidates = []
    if obj_start != -1 and obj_end != -1 and obj_end > obj_start:
        candidates.append(text[obj_start:obj_end + 1])
    if arr_start != -1 and arr_end != -1 and arr_end > arr_start:
        candidates.append(text[arr_start:arr_end + 1])

    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue

    # 4. 全部失败
    logger.warning("JSON 解析失败，原始内容: %s", text[:200])
    return default if default is not None else {}
