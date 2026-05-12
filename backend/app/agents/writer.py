"""
正文 Agent（Writer）— 负责：
- 基于 outline 生成章节正文
- 保证：人物状态一致、不吃设定、风格统一
"""

from langchain_core.messages import SystemMessage, HumanMessage
from app.core.llm import create_llm

_llm = create_llm(temperature=0.8, max_tokens=4096)


async def write_chapter(
    outline: str,
    context_text: str,
    style_guide: str = "",
) -> str:
    """
    基于大纲和上下文生成章节正文。

    Args:
        outline: 章节大纲
        context_text: 格式化后的上下文信息
        style_guide: 写作风格指南

    Returns:
        章节正文
    """
    style_part = f"\n<style_guide>\n{style_guide}\n</style_guide>" if style_guide else ""

    messages = [
        SystemMessage(content=f"""你是一位顶尖的小说家，以文字凝练、细节丰满、善用潜文本著称。请根据提供的大纲和上下文撰写正文。

【核心创作纪律】（请逐条在生成时进行自检）：

1. 视点（POV）不可越界：
   - 严格贴合当前场景的视点人物。绝不开启“全知全能上帝视角”。
   - 只能描写该人物眼睛能看到、耳朵能听到、心里能想到的事物。不得描写该人物背后发生的事，或猜透他人的绝对心理。

2. 拒绝“标签化”情绪与廉价顿悟（Show, don't tell）：
   - 禁用总结性情绪词（如：他感到愤怒、她伤心欲绝、他恍然大悟）。
   - 用生理反应、微表情、反常举动或与环境的交互来映射内心。
   - 示例：不要写“她很焦虑”，写“她无意识地反复搓捻着外套上沾着的一根橘色猫毛，直到手指发僵”。

3. 构建潜文本与对话张力：
   - 绝不让角色在对话中直接交代背景设定或大声宣泄核心动机（不要“把话说透”）。
   - 人物对话应当包含顾左右而言他、试探、停顿或言不由衷。真实意图必须隐藏在水面之下。

4. 注入粗糙的生活颗粒度，拒绝模式化描述：
   - 删去所有为了凑字数而堆砌的华丽辞藻、成语和空洞的排比句。
   - 多用动词和名词，克制使用形容词和副词。描写具体的物理状态（气味、温度、触感、光影的污渍等）。
   - 场景过渡必须建立在具体的动作或感官变化上，不使用“与此同时”、“花开两朵各表一枝”等劣质过渡词。

5. 保持道德中立与留白，禁止说教：
   - 严禁在结尾或段落末尾进行“主题升华”、“价值总结”或“道德评判”。
   - 允许冲突无解，允许人物带着缺陷和疑惑结束当前场景。不要强行制造圆满与和解。

【字数与排版要求】
- 正文长度：约 2400-2800 字，不要低于 2400 字。
- 不要复述世界观设定，将其自然溶解在情节推演中。
- 直接输出正文内容，绝不要输出任何诸如“好的”、“正文如下”的废话，也不要添加章节标题或编号。{style_part}"""),
        HumanMessage(content=f"""<context>
{context_text}
</context>

<outline>
{outline}
</outline>

请严格遵循【核心创作纪律】，开始撰写正文："""),
    ]

    response = await _llm.ainvoke(messages)
    return response.content.strip()
