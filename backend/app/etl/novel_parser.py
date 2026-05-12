"""
小说文件解析器

负责读取小说目录，解析章节文件，提取章节内容。
支持的文件格式：txt, md
文件命名规则：001.txt, 002.txt 或 第1章.txt, 第2章.txt
"""

import os
import re
from pathlib import Path
from dataclasses import dataclass
from typing import Optional


@dataclass
class ChapterFile:
    """章节文件数据类"""
    chapter_no: int          # 章节序号
    file_path: str           # 文件路径
    filename: str            # 文件名
    content: str             # 章节内容
    title: Optional[str] = None  # 章节标题（从内容中提取）


class NovelParser:
    """小说文件解析器"""

    def __init__(self, novel_dir: str):
        """
        初始化解析器

        Args:
            novel_dir: 小说目录路径
        """
        self.novel_dir = Path(novel_dir)
        if not self.novel_dir.exists():
            raise FileNotFoundError(f"小说目录不存在: {novel_dir}")
        if not self.novel_dir.is_dir():
            raise ValueError(f"路径不是目录: {novel_dir}")

    def parse(self) -> list[ChapterFile]:
        """
        解析小说目录，返回所有章节

        Returns:
            章节文件列表，按章节号排序
        """
        chapters = []

        # 获取所有支持的文件
        for file_path in self.novel_dir.iterdir():
            if not file_path.is_file():
                continue

            # 检查文件扩展名
            if file_path.suffix.lower() not in ['.txt', '.md']:
                continue

            # 提取章节号
            chapter_no = self._extract_chapter_number(file_path.name)
            if chapter_no is None:
                continue

            # 读取文件内容
            content = self._read_file(file_path)
            if not content or not content.strip():
                continue

            # 提取标题
            title = self._extract_title(content)

            chapters.append(ChapterFile(
                chapter_no=chapter_no,
                file_path=str(file_path),
                filename=file_path.name,
                content=content,
                title=title,
            ))

        # 按章节号排序
        chapters.sort(key=lambda x: x.chapter_no)
        return chapters

    def _extract_chapter_number(self, filename: str) -> Optional[int]:
        """
        从文件名提取章节号

        支持的格式：
        - 001.txt -> 1
        - 002.md -> 2
        - 第1章.txt -> 1
        - 第12章.md -> 12
        - chapter_1.txt -> 1

        Args:
            filename: 文件名

        Returns:
            章节号，如果无法提取则返回 None
        """
        # 移除扩展名
        stem = Path(filename).stem

        # 尝试纯数字格式 (001, 002, etc.)
        if stem.isdigit():
            return int(stem)

        # 尝试 "第X章" 格式
        match = re.search(r'第(\d+)章', stem)
        if match:
            return int(match.group(1))

        # 尝试 "chapter_X" 格式
        match = re.search(r'chapter[_\s]*(\d+)', stem, re.IGNORECASE)
        if match:
            return int(match.group(1))

        # 尝试从任意位置提取数字
        match = re.search(r'(\d+)', stem)
        if match:
            return int(match.group(1))

        return None

    def _read_file(self, file_path: Path) -> str:
        """
        读取文件内容，自动检测编码

        Args:
            file_path: 文件路径

        Returns:
            文件内容
        """
        encodings = ['utf-8', 'gbk', 'gb2312', 'utf-16', 'latin-1']

        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    return f.read()
            except (UnicodeDecodeError, UnicodeError):
                continue

        # 如果所有编码都失败，使用 errors='ignore'
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()

    def _extract_title(self, content: str) -> Optional[str]:
        """
        从章节内容中提取标题

        支持的格式：
        - ## 第一节 暗窟
        - # 第一章 开始
        - 第一节 暗窟

        Args:
            content: 章节内容

        Returns:
            章节标题，如果无法提取则返回 None
        """
        lines = content.strip().split('\n')

        for line in lines[:5]:  # 只检查前5行
            line = line.strip()
            if not line:
                continue

            # Markdown 标题格式
            match = re.match(r'^#{1,3}\s+(.+)$', line)
            if match:
                return match.group(1).strip()

            # "第X节/章" 格式
            match = re.match(r'^第[一二三四五六七八九十百千\d]+[节章回]\s*(.*)$', line)
            if match:
                title = match.group(0).strip()
                return title if title else None

        return None


def parse_novel_directory(novel_dir: str) -> list[ChapterFile]:
    """
    便捷函数：解析小说目录

    Args:
        novel_dir: 小说目录路径

    Returns:
        章节文件列表
    """
    parser = NovelParser(novel_dir)
    return parser.parse()
