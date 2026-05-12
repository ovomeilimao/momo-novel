---
name: writing
description: 小说写作核心 Skill，支持大纲生成、正文撰写、AI味检测和去AI化改写
version: 2.1.0
author: momo-novel
category: creative_assist
tags: [writing, novel, outline, content, ai-smell, humanize, multi-novel, fight-scene]
---

# Writing Skill

小说创作的核心 Skill，提供完整的章节写作能力。

## 支持的操作

- **generate_outline** — 根据上下文生成章节大纲
- **write_content** — 根据大纲撰写章节正文
- **check_ai_smell** — 检测文本的 AI 味程度
- **humanize** — 去 AI 化改写，使文本更自然

## 特性

- 8 层分层提示词架构（创作宪法 → 写作铁律 → 去AI味铁律 → 代入感六支柱 → 黄金三章 → 看点密集度 → 小说风格 → 禁止项）
- 支持流式输出（stream_content）
- 零 LLM 成本的 AI 味检测
- 上下文感知（角色、伏笔、近期章节）

