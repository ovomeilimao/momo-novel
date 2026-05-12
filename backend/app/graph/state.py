"""LangGraph 全局 State 定义"""

from typing import TypedDict, Optional


class NovelState(TypedDict):
    # 输入
    novel_id: str
    chapter_no: int
    user_instruction: str

    # 上下文
    context: dict              # NovelContext.to_dict()
    context_text: str          # 格式化后的 prompt 文本

    # 规划
    outline: str               # 章节大纲

    # 正文
    chapter_content: str       # 章节正文
    chapter_id: str            # 章节数据库 ID

    # 校验
    review_status: str         # pending / approved / rejected
    review_type: str           # outline / content
    modified_content: Optional[str]  # 用户修改后的内容
    validation_report: Optional[dict]  # 后写校验报告（零LLM成本）
    audit_report: Optional[dict]       # 连续性审计报告（LLM-based）

    # 双版本支持
    original_content: Optional[str]       # LLM 修复前的原文
    fixed_content: Optional[str]          # LLM 修复后的版本
    llm_validation_report: Optional[dict] # LLM 校验结果（含 violations + summary）
    selected_version: Optional[str]       # 用户选择的版本："original" / "fixed"

    # 元信息
    style_guide: str
    error: Optional[str]
