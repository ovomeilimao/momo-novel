"""
Skill 系统 — 为 Agent 提供结构化的可调用能力

Skill 是一种模块化的能力单元，每个 Skill 包含：
- 元数据定义（SKILL.md）
- 提示词模板（prompt.md）
- 输入输出结构（schema.json）
- 执行逻辑（handler.py）
- 示例和领域知识（examples/, memory/）

使用方式：
    from app.skills import skill_loader

    # 获取 Skill
    skill = skill_loader.get("writing")

    # 执行 Skill
    result = await skill.execute(
        operation="write_content",
        chapter_no=1,
        outline="..."
    )
"""

from app.skills.loader import SkillLoader
from pathlib import Path

# 全局 Skill 加载器
skills_dir = Path(__file__).parent
skill_loader = SkillLoader(skills_dir)

# 在模块导入时自动加载所有 Skill
skill_loader.load_all()

__all__ = ["skill_loader", "SkillLoader"]
