"""
Skill 加载器 — 动态加载和管理所有 Skill

SkillLoader 负责：
1. 扫描 skills/ 目录下的所有 Skill
2. 动态加载每个 Skill 的 handler.py
3. 实例化 Skill 对象并注册到内存
4. 提供 Skill 查询和列表接口

使用示例：
    from app.skills.loader import SkillLoader
    from pathlib import Path

    # 创建加载器
    loader = SkillLoader(Path("app/skills"))

    # 加载所有 Skill
    loader.load_all()

    # 获取特定 Skill
    skill = loader.get("character_consistency")

    # 列出所有 Skill
    all_skills = loader.list_all()
"""

from pathlib import Path
from typing import Dict, Type, Optional
import importlib.util
import logging
from app.skills.base import BaseSkill

logger = logging.getLogger(__name__)


class SkillLoader:
    """
    Skill 动态加载器

    扫描指定目录，自动发现并加载所有符合规范的 Skill。

    Skill 目录规范：
    - 必须包含 SKILL.md（元数据定义）
    - 必须包含 handler.py（执行逻辑）
    - handler.py 中必须有一个继承自 BaseSkill 的类
    """

    def __init__(self, skills_dir: Path):
        """
        初始化 Skill 加载器

        Args:
            skills_dir: Skills 根目录路径（如 backend/app/skills）
        """
        self.skills_dir = skills_dir
        self._skills: Dict[str, BaseSkill] = {}  # {skill_name: skill_instance}

    def load_all(self):
        """
        加载所有 Skill

        遍历 skills_dir 下的所有子目录，尝试加载每个 Skill。
        加载失败的 Skill 会记录警告日志，但不会中断整个加载过程。

        加载流程：
        1. 检查目录是否包含 SKILL.md
        2. 检查目录是否包含 handler.py
        3. 动态导入 handler.py 模块
        4. 查找继承自 BaseSkill 的类
        5. 实例化 Skill 对象
        6. 注册到 _skills 字典
        """
        logger.info(f"开始加载 Skills，目录: {self.skills_dir}")

        # 遍历所有子目录
        for skill_dir in self.skills_dir.iterdir():
            # 跳过非目录项
            if not skill_dir.is_dir():
                continue

            # 跳过 Python 包目录（如 __pycache__）
            if skill_dir.name.startswith("__"):
                continue

            # 检查是否有 SKILL.md（必需）
            if not (skill_dir / "SKILL.md").exists():
                logger.debug(f"跳过 {skill_dir.name}：缺少 SKILL.md")
                continue

            # 检查是否有 handler.py（必需）
            handler_file = skill_dir / "handler.py"
            if not handler_file.exists():
                logger.warning(f"跳过 {skill_dir.name}：缺少 handler.py")
                continue

            # 尝试加载 Skill
            try:
                skill_class = self._load_skill_class(handler_file)
                if skill_class:
                    # 实例化 Skill
                    skill_instance = skill_class(skill_dir)

                    # 注册到字典
                    skill_name = skill_instance.metadata.name
                    self._skills[skill_name] = skill_instance

                    logger.info(
                        f"✓ 加载 Skill: {skill_name} "
                        f"(v{skill_instance.metadata.version}, "
                        f"category: {skill_instance.metadata.category})"
                    )
                else:
                    logger.warning(f"跳过 {skill_dir.name}：未找到 BaseSkill 子类")

            except Exception as e:
                logger.error(f"加载 Skill {skill_dir.name} 失败: {e}", exc_info=True)

        logger.info(f"Skill 加载完成，共加载 {len(self._skills)} 个")

    def _load_skill_class(self, handler_file: Path) -> Optional[Type[BaseSkill]]:
        """
        动态加载 Skill 类

        使用 importlib 动态导入 handler.py 模块，并查找其中继承自 BaseSkill 的类。

        Args:
            handler_file: handler.py 文件路径

        Returns:
            Type[BaseSkill] | None: Skill 类，如果未找到则返回 None

        Raises:
            Exception: 如果模块导入失败
        """
        # 创建模块规范
        module_name = f"skill_handler_{handler_file.parent.name}"
        spec = importlib.util.spec_from_file_location(module_name, handler_file)

        if spec is None or spec.loader is None:
            logger.error(f"无法创建模块规范: {handler_file}")
            return None

        # 从规范创建模块
        module = importlib.util.module_from_spec(spec)

        # 执行模块（导入代码）
        spec.loader.exec_module(module)

        # 查找继承自 BaseSkill 的类
        for attr_name in dir(module):
            attr = getattr(module, attr_name)

            # 检查是否是类，且继承自 BaseSkill，且不是 BaseSkill 本身
            if (
                isinstance(attr, type)
                and issubclass(attr, BaseSkill)
                and attr != BaseSkill
            ):
                return attr

        return None

    def get(self, skill_name: str) -> Optional[BaseSkill]:
        """
        获取指定 Skill

        Args:
            skill_name: Skill 名称（如 character_consistency）

        Returns:
            BaseSkill | None: Skill 实例，如果不存在则返回 None
        """
        return self._skills.get(skill_name)

    def list_all(self) -> list[str]:
        """
        列出所有已加载的 Skill 名称

        Returns:
            list[str]: Skill 名称列表
        """
        return list(self._skills.keys())

    def get_by_category(self, category: str) -> list[BaseSkill]:
        """
        按分类获取 Skill

        Args:
            category: 分类名称（如 quality_check, creative_assist）

        Returns:
            list[BaseSkill]: 该分类下的所有 Skill
        """
        return [
            skill
            for skill in self._skills.values()
            if skill.metadata.category == category
        ]

    def get_by_tag(self, tag: str) -> list[BaseSkill]:
        """
        按标签获取 Skill

        Args:
            tag: 标签名称（如 character, plot, consistency）

        Returns:
            list[BaseSkill]: 包含该标签的所有 Skill
        """
        return [
            skill
            for skill in self._skills.values()
            if tag in skill.metadata.tags
        ]

    def reload(self, skill_name: str):
        """
        重新加载指定 Skill（用于开发调试）

        Args:
            skill_name: Skill 名称

        Raises:
            ValueError: 如果 Skill 不存在
        """
        skill = self._skills.get(skill_name)
        if not skill:
            raise ValueError(f"Skill '{skill_name}' 不存在")

        skill_dir = skill.skill_dir
        handler_file = skill_dir / "handler.py"

        # 重新加载
        skill_class = self._load_skill_class(handler_file)
        if skill_class:
            self._skills[skill_name] = skill_class(skill_dir)
            logger.info(f"✓ 重新加载 Skill: {skill_name}")
        else:
            logger.error(f"重新加载 Skill {skill_name} 失败")
