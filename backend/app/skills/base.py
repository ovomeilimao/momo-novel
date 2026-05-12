"""
Skill 基类 — 定义 Skill 的标准结构和加载逻辑

每个 Skill 都继承自 BaseSkill，并实现 execute() 方法。
BaseSkill 负责：
1. 从目录中加载所有配置文件（SKILL.md, prompt.md, schema.json 等）
2. 解析元数据和结构定义
3. 提供提示词构建能力
4. 定义执行接口
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
from pathlib import Path
import json
from pydantic import BaseModel


class SkillMetadata(BaseModel):
    """
    Skill 元数据模型

    从 SKILL.md 的 frontmatter 中解析得到，包含 Skill 的基本信息。
    """
    name: str                           # Skill 唯一标识符（如 character_consistency）
    description: str                    # Skill 功能描述
    version: str                        # 版本号（如 1.0.0）
    author: Optional[str] = None        # 作者
    category: str                       # 分类（如 quality_check, creative_assist）
    tags: list[str] = []                # 标签列表（用于搜索和过滤）


class SkillSchema(BaseModel):
    """
    Skill 输入输出结构定义

    从 schema.json 中加载，用于：
    1. 运行时参数验证
    2. 自动生成 API 文档
    3. 前端表单生成
    """
    input_schema: Dict[str, Any]        # JSON Schema 格式的输入定义
    output_schema: Dict[str, Any]       # JSON Schema 格式的输出定义


class BaseSkill(ABC):
    """
    Skill 基类

    所有自定义 Skill 都需要继承此类，并实现 execute() 方法。

    目录结构示例：
        my_skill/
        ├── SKILL.md          # 必需：元数据定义
        ├── prompt.md         # 可选：提示词模板
        ├── schema.json       # 可选：输入输出结构
        ├── tools.json        # 可选：可调用工具声明
        ├── handler.py        # 必需：执行逻辑
        ├── examples/         # 可选：示例文件
        │   └── case1.md
        └── memory/           # 可选：领域知识
            └── rules.md

    使用示例：
        class MySkill(BaseSkill):
            async def execute(self, **kwargs) -> Any:
                # 构建提示词
                prompt = self.build_prompt(**kwargs)

                # 调用 LLM
                result = await self.llm.ainvoke(prompt)

                return result
    """

    def __init__(self, skill_dir: Path):
        """
        初始化 Skill

        Args:
            skill_dir: Skill 所在目录的路径

        Raises:
            FileNotFoundError: 如果 SKILL.md 不存在
        """
        self.skill_dir = skill_dir

        # 加载各类配置文件
        self.metadata = self._load_metadata()          # 元数据
        self.prompt_template = self._load_prompt()     # 提示词模板
        self.schema = self._load_schema()              # 输入输出结构
        self.tools = self._load_tools()                # 工具声明
        self.examples = self._load_examples()          # 示例
        self.memory = self._load_memory()              # 领域知识

    def _load_metadata(self) -> SkillMetadata:
        """
        从 SKILL.md 加载元数据

        SKILL.md 格式：
            ---
            name: my_skill
            description: 这是一个示例 Skill
            version: 1.0.0
            category: example
            tags: [demo, test]
            ---

            # Skill 详细说明
            ...

        Returns:
            SkillMetadata: 解析后的元数据对象

        Raises:
            FileNotFoundError: 如果 SKILL.md 不存在
        """
        skill_md = self.skill_dir / "SKILL.md"
        if not skill_md.exists():
            raise FileNotFoundError(f"SKILL.md not found in {self.skill_dir}")

        content = skill_md.read_text(encoding="utf-8")
        metadata = self._parse_frontmatter(content)
        return SkillMetadata(**metadata)

    def _load_prompt(self) -> str:
        """
        加载提示词模板

        prompt.md 中可以使用 {variable} 占位符，在 build_prompt() 时替换。

        Returns:
            str: 提示词模板内容，如果文件不存在则返回空字符串
        """
        prompt_file = self.skill_dir / "prompt.md"
        if prompt_file.exists():
            return prompt_file.read_text(encoding="utf-8")
        return ""

    def _load_schema(self) -> Optional[SkillSchema]:
        """
        加载输入输出结构定义

        schema.json 格式：
            {
              "input_schema": {
                "type": "object",
                "properties": {
                  "param1": {"type": "string"},
                  "param2": {"type": "integer"}
                },
                "required": ["param1"]
              },
              "output_schema": {
                "type": "object",
                "properties": {
                  "result": {"type": "string"}
                }
              }
            }

        Returns:
            SkillSchema | None: 解析后的结构对象，如果文件不存在则返回 None
        """
        schema_file = self.skill_dir / "schema.json"
        if schema_file.exists():
            data = json.loads(schema_file.read_text(encoding="utf-8"))
            return SkillSchema(**data)
        return None

    def _load_tools(self) -> list[Dict[str, Any]]:
        """
        加载工具声明

        tools.json 格式：
            [
              {
                "name": "search_database",
                "description": "搜索数据库",
                "parameters": {...}
              }
            ]

        Returns:
            list: 工具声明列表，如果文件不存在则返回空列表
        """
        tools_file = self.skill_dir / "tools.json"
        if tools_file.exists():
            return json.loads(tools_file.read_text(encoding="utf-8"))
        return []

    def _load_examples(self) -> list[str]:
        """
        加载示例文件

        从 examples/ 目录加载所有 .md 文件，用于 few-shot learning。

        Returns:
            list[str]: 示例内容列表
        """
        examples_dir = self.skill_dir / "examples"
        if not examples_dir.exists():
            return []

        examples = []
        for example_file in sorted(examples_dir.glob("*.md")):
            examples.append(example_file.read_text(encoding="utf-8"))
        return examples

    def _load_memory(self) -> Dict[str, str]:
        """
        加载领域知识

        从 memory/ 目录加载所有 .md 文件，作为 Skill 的长期记忆。

        Returns:
            dict: {文件名: 内容} 的字典
        """
        memory_dir = self.skill_dir / "memory"
        if not memory_dir.exists():
            return {}

        memory = {}
        for mem_file in sorted(memory_dir.glob("*.md")):
            memory[mem_file.stem] = mem_file.read_text(encoding="utf-8")
        return memory

    def _parse_frontmatter(self, content: str) -> Dict[str, Any]:
        """
        解析 Markdown frontmatter（YAML 格式）

        Args:
            content: Markdown 文件内容

        Returns:
            dict: 解析后的 frontmatter 字典
        """
        if not content.startswith("---"):
            return {}

        parts = content.split("---", 2)
        if len(parts) < 3:
            return {}

        try:
            import yaml
            return yaml.safe_load(parts[1])
        except Exception:
            return {}

    def build_prompt(self, **kwargs) -> str:
        """
        构建完整的提示词

        将以下内容组合成最终提示词：
        1. prompt.md 模板（替换占位符）
        2. examples/ 中的示例
        3. memory/ 中的领域知识

        Args:
            **kwargs: 用于替换模板中占位符的变量

        Returns:
            str: 构建好的完整提示词
        """
        prompt = self.prompt_template

        # 注入示例（用于 few-shot learning）
        if self.examples:
            examples_text = "\n\n".join([
                f"## 示例 {i+1}\n{ex}"
                for i, ex in enumerate(self.examples)
            ])
            prompt += f"\n\n# 参考示例\n{examples_text}"

        # 注入领域知识
        if self.memory:
            memory_text = "\n\n".join([
                f"## {k}\n{v}"
                for k, v in self.memory.items()
            ])
            prompt += f"\n\n# 领域知识\n{memory_text}"

        # 替换占位符
        try:
            return prompt.format(**kwargs)
        except KeyError as e:
            raise ValueError(f"Missing required parameter in prompt template: {e}")

    @abstractmethod
    async def execute(self, **kwargs) -> Any:
        """
        执行 Skill（抽象方法，子类必须实现）

        Args:
            **kwargs: Skill 执行所需的参数

        Returns:
            Any: Skill 执行结果
        """
        pass
