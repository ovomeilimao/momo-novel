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
- **多小说支持**：通过 novel_id 加载不同的小说风格配置
- **打斗场景分析**：针对战斗场景的专业写作指导

## 多小说支持

通过在 execute 方法中传入 `novel_id` 参数，可以加载对应的小说风格配置：

```python
result = await skill.execute(
    operation="write_content",
    chapter_no=1,
    context=context,
    outline=outline,
    novel_id="194879",  # 指定小说ID
)
```

### 支持的小说

- **从斩妖除魔开始长生不死**（默认）
  - ID: 165014
  - 风格：现代口语化+古风混搭，短句为主，黑色幽默

- **苟在初圣魔门当人材**
  - ID: 194879
  - 风格：现代网络用语与古典修仙词汇混搭，魔门风，轮回设定

## 打斗场景分析

针对战斗场景的专业写作指导，包括：

- 战斗开场技巧（环境变化、气势压迫）
- 战斗推进层次（试探-交锋-爆发-决胜）
- 法宝和神通的描写方法
- 心理活动和战略思考的穿插
- 以弱胜强的合理铺垫

### 打斗场景写作原则

1. 斗法不以实力论，智谋同样重要
2. 善用法宝和神通的组合，创造战术优势
3. 以弱胜强是常态，但需要合理的铺垫
4. 战斗中穿插心理活动，展现角色性格
5. 留有余韵，不急于收尾
