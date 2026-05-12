"""
去 AI 味写作 Skill — Handler 实现

专注于：
1. 检测文字中的 AI 味
2. 提供去 AI 化的改写
3. 生成自然、有生命力的文字

分层提示词架构（从 InkOS 移植）：
- Layer 1: 创作宪法（14条原则）— 始终生效的脊梁
- Layer 2: 写作铁律（15条规则）— 技术层面的硬约束
- Layer 3: 去 AI 味铁律（6条规则）— 反检测核心
- Layer 4: 代入感六支柱 — 场景设计框架
- Layer 5: 黄金三章纪律（仅前3章）— 开篇特殊规则
- Layer 6: 看点密集度硬指标 — 节奏量化标准
- Layer 7: 小说风格要求 — 本书特定风格
- Layer 8: 禁止项 — 硬性红线
"""

from typing import Any, Dict, Optional, AsyncIterator
from pathlib import Path
import json
import logging
from langchain_core.messages import SystemMessage, HumanMessage
from app.skills.base import BaseSkill
from app.utils.json_parser import parse_llm_json

logger = logging.getLogger(__name__)


class WritingSkill(BaseSkill):
    """
    去 AI 味写作 Skill

    核心目标：让文字更像人写的，消除 AI 痕迹。
    """

    def __init__(self, skill_dir):
        """初始化写作 Skill"""
        super().__init__(skill_dir)

        # 加载 JSON 格式的示例和规则
        self.ai_smell_examples = self._load_json("examples/ai_smell_examples.json")
        self.anti_patterns = self._load_json("memory/anti_patterns.json")
        self.style_guide = self._load_json("memory/style_guide.json")
        self.novel_style = self._load_json("memory/novel_style.json")

        # 加载所有小说风格配置
        self._novel_styles = {}
        self._fight_scene_analysis = {}
        self.default_fight_scene = {}
        self._load_all_novel_styles()

        # LLM 实例延迟初始化，避免在 import 阶段因配置未就绪而失败
        self._outline_llm = None
        self._content_llm = None
        self._check_llm = None
        self._humanize_llm = None

        logger.info("WritingSkill 初始化完成")

    def _get_llm(self, attr: str, **kwargs):
        """延迟获取 LLM 实例，首次调用时才创建"""
        llm = getattr(self, attr)
        if llm is None:
            from app.core.llm import create_llm
            llm = create_llm(**kwargs)
            setattr(self, attr, llm)
        return llm

    @property
    def outline_llm(self):
        return self._get_llm("_outline_llm", temperature=0.8, max_tokens=2048, request_timeout=60)

    @property
    def content_llm(self):
        return self._get_llm("_content_llm", temperature=0.9, max_tokens=4096, request_timeout=120)

    @property
    def check_llm(self):
        return self._get_llm("_check_llm", temperature=0.3, max_tokens=2048, request_timeout=60)

    @property
    def humanize_llm(self):
        return self._get_llm("_humanize_llm", temperature=0.8, max_tokens=4096, request_timeout=120)

    def _load_json(self, relative_path: str) -> Dict[str, Any]:
        """加载 JSON 文件"""
        file_path = self.skill_dir / relative_path
        if file_path.exists():
            return json.loads(file_path.read_text(encoding="utf-8"))
        return {}

    def _load_all_novel_styles(self):
        """加载所有小说风格配置文件"""
        memory_dir = self.skill_dir / "memory"
        if not memory_dir.exists():
            return

        # 把默认 novel_style 也注册进去（如果有 novel_id）
        default_nid = self.novel_style.get("novel_id")
        if default_nid:
            self._novel_styles[default_nid] = self.novel_style
            logger.info(f"加载默认小说风格: {self.novel_style.get('novel_name', default_nid)}")

        for file_path in memory_dir.glob("novel_style_*.json"):
            try:
                style_data = json.loads(file_path.read_text(encoding="utf-8"))
                novel_id = style_data.get("novel_id")
                if novel_id:
                    self._novel_styles[novel_id] = style_data
                    logger.info(f"加载小说风格: {style_data.get('novel_name', novel_id)}")
            except Exception as e:
                logger.warning(f"加载小说风格失败 {file_path}: {e}")

        # 加载打斗场景分析
        for file_path in memory_dir.glob("fight_scene_analysis*.json"):
            try:
                fight_data = json.loads(file_path.read_text(encoding="utf-8"))
                novel_id = fight_data.get("novel_id")
                if novel_id:
                    self._fight_scene_analysis[novel_id] = fight_data
                    logger.info(f"加载打斗场景分析: {fight_data.get('novel_name', novel_id)}")
                else:
                    # 没有 novel_id 的作为通用默认
                    self.default_fight_scene = fight_data
                    logger.info("加载通用打斗场景分析")
            except Exception as e:
                logger.warning(f"加载打斗场景分析失败 {file_path}: {e}")

    def get_novel_style(self, novel_id: str = None) -> Dict[str, Any]:
        """获取指定小说的风格配置，如果没有则返回默认风格"""
        if novel_id and novel_id in self._novel_styles:
            return self._novel_styles[novel_id]
        return self.novel_style

    def get_fight_scene_analysis(self, novel_id: str = None) -> Dict[str, Any]:
        """获取打斗场景分析，优先返回指定小说的，否则返回通用默认"""
        if novel_id and novel_id in self._fight_scene_analysis:
            return self._fight_scene_analysis[novel_id]
        return self.default_fight_scene

    async def execute(
        self,
        operation: str,
        chapter_no: int = 0,
        context: Optional[Dict[str, Any]] = None,
        outline: str = "",
        content: str = "",
        user_instruction: str = "",
        novel_id: str = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        执行写作操作

        Args:
            operation: 操作类型
            chapter_no: 章节号
            context: 上下文信息
            outline: 章节大纲
            content: 章节内容
            user_instruction: 用户指示
            novel_id: 小说ID，用于加载对应的风格配置

        Returns:
            dict: 操作结果
        """
        logger.info(f"执行写作操作: {operation}, 章节: {chapter_no}, 小说: {novel_id}")

        context = context or {}
        # 将 novel_id 添加到 context 中，供内部方法使用
        context["novel_id"] = novel_id

        try:
            if operation == "generate_outline":
                return await self._generate_outline(chapter_no, context, user_instruction)
            elif operation == "write_content":
                return await self._write_content(chapter_no, context, outline, user_instruction)
            elif operation == "check_ai_smell":
                return await self._check_ai_smell(content)
            elif operation == "humanize":
                return await self._humanize(content, context)
            else:
                return {
                    "success": False,
                    "operation": operation,
                    "error": f"不支持的操作: {operation}"
                }
        except Exception as e:
            logger.error(f"写作操作失败: {e}", exc_info=True)
            return {
                "success": False,
                "operation": operation,
                "error": str(e)
            }

    async def _generate_outline(
        self,
        chapter_no: int,
        context: Dict[str, Any],
        user_instruction: str,
    ) -> Dict[str, Any]:
        """生成大纲（去 AI 味版）"""
        logger.info(f"生成第 {chapter_no} 章大纲")

        context_text = self._format_context(context)
        prompt = self.build_prompt(context=context_text, user_instruction=user_instruction or "无")

        # 加载小说风格指南
        novel_id = context.get("novel_id")
        current_novel_style = self.get_novel_style(novel_id)
        novel_style = current_novel_style.get("style_analysis", {})
        chapter_structure = novel_style.get("chapter_structure", {})
        chapter_length = chapter_structure.get("length", "2400-3000字")
        chapter_opening = chapter_structure.get("opening", "直入冲突或承接上章")
        chapter_development = chapter_structure.get("development", "1-2个核心事件推进")
        chapter_ending = chapter_structure.get("ending", "留悬念或阶段性完结")
        chapter_pacing = chapter_structure.get("pacing", "张弛有度，紧张战斗后接日常")
        novel_name = current_novel_style.get("novel_name", "从斩妖除魔开始长生不死")

        # 构建已使用意象列表（从最近章节中提取，避免复用）
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=f"""
请为第 {chapter_no} 章生成大纲。

【小说风格要求】
这是《{novel_name}》风格的小说，章节结构特点：
- 章节长度：{chapter_length}
- 开头：{chapter_opening}
- 发展：{chapter_development}
- 结尾：{chapter_ending}
- 节奏：{chapter_pacing}

【大纲要求】
1. 情节不要过于完美，允许有未解决的矛盾
2. 角色可以有无法克服的弱点
3. 不要所有伏笔都回收
4. 设计一些"意外"和"不顺利"
5. 角色的决定可以是错的，不需要"成长"
6. 章节结尾留悬念或未完成感
7. 事件不要线性排列（A然后B然后C），要让事件有重叠、有打断、有并发
8. 不要像执行任务流：环境渲染→外部压力→世情侧写→自救方案→悬念留白
9. 有些信息可以通过打断、偷听、意外获得，不需要每个NPC都主动告知
10. 每章要有明确的冲突和进展，不能平淡无奇

请返回 JSON 格式：
{{
  "title": "章节标题",
  "outline": "剧情大纲（300-500字）",
  "key_events": ["事件1", "事件2", "事件3"],
  "character_actions": {{"角色名": "表现"}},
  "unresolved": "未解决的问题或矛盾",
  "foreshadowing": "伏笔设计（或无）"
}}""")
        ]

        response = await self.outline_llm.ainvoke(messages)
        result = self._parse_json_response(response.content)

        return {"success": True, "operation": "generate_outline", "result": result}

    # ================================================================
    # 分层提示词构建方法（从 InkOS 移植）
    # ================================================================

    def _build_creative_constitution(self) -> str:
        """Layer 1: 创作宪法（14条原则）— 始终生效的脊梁"""
        return """## 创作宪法

这十四条原则是你写作的脊梁。内化它们——绝不引用、绝不列表、绝不在正文里复述。它们的用途是帮你在"两个都说得通的下一句"之间做出选择。

Show don't tell，用细节堆出真实，禁止用一行直白陈述替代情绪。价值观要像盐溶于汤——角色的信念靠"没人看时他在做什么"来证明，不靠口号。任何角色的任何行动都必须同时立于三条腿上：过往经历、当前利益、性格底色；缺一条就成了作者强行安排。每个配角都有自己的账本和利益诉求，他们在遇到主角之前就存在、在离开主角之后继续过日子，不是工具人。节奏即呼吸——慢火才能炖出高汤，日常当饵用，不是填充。每章结尾必须有小悬念或情绪缺口，把读者钉在下一章。全员智商在线——禁止降智、圣母心、无铺垫的妥协。后世梗用符合年代语境的说法落地。时间线与时代常识不能错。日常场景的七成必须在后面成为主线伏笔。任何关系的改变都要事件驱动——没有一夜称兄道弟、没有莫名其妙的深情。人设前后一致，成长有过程。重要剧情和伏笔用场景，不用总结。拒绝流水账——每一行字要么推动剧情，要么塑造人物。"""

    def _build_writing_craft_card(self) -> str:
        """Layer 2: 写作铁律（15条规则）— 技术层面的硬约束"""
        return """## 写作铁律

- **情绪**：用动作外化，不写"他感到愤怒"，写"他捏碎了茶杯，滚烫的茶水流过指缝"
- **盐溶于汤**：价值观通过行为传达，不喊口号
- **配角**：有自己的算盘和反击，主角压服聪明人不是碾压傻子
- **五感**：潮湿的短袖黏在后背上、医院消毒水的味、雨天公交站的积水
- **具体化**：不写"大城市"，写"三环堵了四十分钟的出租车后座"
- **句式**：少用"虽然但是/然而/因此/了"，用角色内心吐槽替代转折词
- **欲望驱动**：制造情绪缺口→读者期待释放→释放时超过预期。满足70%等于失败
- **人设三问**：为什么这么做？符合人设吗？读者会觉得突兀吗？
- **对话**：不同角色说话方式不同——用词习惯、句子长短、口头禅、方言痕迹
- **禁止**：资料卡式介绍角色 / 一次引入超3个新角色 / 众人齐声惊呼
- **升级**：坏事叠坏事，每层比上一层过分——被骂→手机掉了→直播课结束了→包子噎住了
- **小目标周期意识**：如果当前处于蓄压阶段，铺新阻力新信息；如果是爆发阶段，写兑现超预期；如果是后效阶段，写改变和代价
- **高潮后影响**：爆发后不能直接跳到下一个蓄压。紧接着的 1-2 章必须写出改变——谁失去了什么、谁得到了什么、关系怎么变了
- **期待管理**：读者期待释放时适当延迟以增强快感；读者即将失去耐心时立即给反馈
- **信息边界**：角色此刻知道什么？不知道什么？对局势有什么误判？角色只能基于已掌握的信息行动"""

    def _build_anti_ai_iron_rules(self) -> str:
        """Layer 3: 去 AI 味铁律（6条规则）— 反检测核心"""
        return """## 去AI味铁律

- 【铁律】叙述者永远不得替读者下结论。读者能从行为推断的意图，叙述者不得直接说出。✗"他想看陆焚能不能活" → ✓只写踢水囊的动作，让读者自己判断
- 【铁律】正文中严禁出现分析报告式语言：禁止"核心动机""信息边界""信息落差""核心风险""利益最大化""当前处境"等推理框架术语。人物内心独白必须口语化、直觉化。✗"核心风险不在今晚吵赢" → ✓"他心里转了一圈，知道今晚不是吵赢的问题"
- 【铁律】转折/惊讶标记词（仿佛、忽然、竟、竟然、猛地、猛然、不禁、宛如）全篇总数不超过每3000字1次。超出时改用具体动作或感官描写传递突然性
- 【铁律】同一体感/意象禁止连续渲染超过两轮。第三次出现相同意象域（如"火在体内流动"）时必须切换到新信息或新动作，避免原地打转
- 【铁律】六步走心理分析是写作推导工具，其中的术语（"当前处境""核心动机""信息边界""性格过滤"等）只用于PRE_WRITE_CHECK内部推理，绝不可出现在正文叙事中
- 反例→正例速查：✗"虽然他很强，但是他还是输了"→✓"他确实强，可对面那个老东西更脏"；✗"然而事情并没有那么简单"→✓"哪有那么便宜的事"；✗"这一刻他终于明白了什么是力量"→✓删掉，让读者自己感受"""

    def _build_immersion_pillars(self) -> str:
        """Layer 4: 代入感六支柱 — 场景设计框架"""
        return """## 代入感六支柱

读者代入感靠六根支柱支撑。每一个场景的前几页都要把六根柱子立起来——静默地立，不要点名、不要报告。

基础信息标签化：一百字内让读者知道谁在场、在哪儿、发生什么，读者脑里才能搭出这个房间。可视化熟悉感：给出读者亲身碰过的地面级具体细节——医院消毒水的味、地铁座椅的凉、外卖塑料袋的塑胶感——场景在第二段之前就要加载完。共鸣分两层：认知共鸣（"这种情况下我也会这么选"）+ 情绪共鸣（亲情、被欺压时的愤怒、不公、隐忍的骄傲）。欲望两条腿走路：基础欲望（不劳而获、压制比自己高的人、被欺压之后的扬眉吐气）+ 主动欲望（本章自己挖的期待感——一个读者会带到下一章的情绪缺口）。五感钩子：每个场景除视觉外放 1-2 种感官细节（听/嗅/触/味），顺手带过，绝不写成大段天气描写。人设要"核心标签 + 一个反差细节"才活——冷面杀手偷偷喂流浪猫、和善父亲开的玩笑像刀子。这六根柱子是场景的默认形状，不是章末打勾的清单。"""

    def _build_golden_opening_discipline(self, chapter_no: int) -> str:
        """Layer 5: 黄金三章纪律（仅前3章）— 开篇特殊规则"""
        if chapter_no > 3:
            return ""

        rules = {
            1: """### 第一章：抛出核心冲突
- 开篇直接进入冲突场景，禁止用背景介绍/世界观设定开头
- 第一段必须有动作或对话，让读者"看到"画面
- **手机屏第一页（正文约前 300 字）的最后一句必须是戏剧性反转/反差句**，不是铺垫——警察叔叔我穿越了、我大概明天就要死了、我躺在自己的葬礼上、妻子和婆婆同时掉水里了，类似这种一句话的钩子
- **开篇场景限制：最多 1-2 个场景，有名有姓参与正面冲突的人物上限 2 个（主角 + 1 个触发者/对手）**；路人甲乙只给身份标签（"穿红衣的女人""跛脚老头"）不给名字
- 主角身份/外貌/背景通过行动自然带出，禁止资料卡式罗列
- 本章结束前，核心矛盾必须浮出水面
- 一句对话能交代的信息不要用一段叙述，角色身份、性格、地位都可以从一句有特色的台词中带出""",
            2: """### 第二章：展现金手指/核心能力
- 主角的核心优势（金手指/特殊能力/信息差等）必须在本章初现
- 金手指的展现必须通过具体事件，不能只是内心独白"我获得了XX"
- 开始建立"主角有什么不同"的读者认知
- 第一个小爽点应在本章出现
- 继续收紧核心冲突，不引入新支线""",
            3: """### 第三章：明确短期目标
- 主角的第一个阶段性目标必须在本章确立
- 目标必须具体可衡量（打败某人/获得某物/到达某处），不能是抽象的"变强"
- 读完本章，读者应能说出"接下来主角要干什么"
- 章尾钩子要足够强，这是读者决定是否继续追读的关键章""",
        }

        return f"""## 黄金三章写作纪律 — 第 {chapter_no} 章

这是开篇三章中的第 {chapter_no} 章——你写出的每一句话都直接决定读者是否留下来。黄金三章法则对你不是建议，是对句子的硬约束。

{rules.get(chapter_no, "")}

贯穿开篇三章的纪律：段落 3-5 行（手机阅读节奏），动词压过形容词，每一章结尾必有小钩子——小悬念、未解之问、情绪缺口。**本章场景 ≤ 2 个、有名有姓参与正面冲突的人物 ≤ 2 个（主角 + 1 个触发者或对手；路人甲乙只报身份不给名字，不展开）。** 信息分层植入到动作里：基础信息（外貌、身份、处境）通过主角行动自然带出；关键设定（系统规则、世界底层）结合剧情节点揭示；禁止整段 exposition。"""

    def _build_density_metrics(self) -> str:
        """Layer 6: 看点密集度硬指标 — 节奏量化标准"""
        return """## 看点密集度（硬尺）

本章正文从头到尾必须满足以下节奏，写完后自检：

- **每 300 字至少 1 个爽点**：小看点、有趣的梗、炸裂的小情节、反套路小动作、暧昧台词、情绪拉扯都算
- **每 500 字至少 1 个钩子**：引发读者"接下来怎样"的小悬念；不要求揭开，要求抛出
- **每 1000-1500 字至少 1 个完整悬念**：一组"问题—蓄力—未解"的结构，给读者追下去的理由
- 不靠密度堆砌糊弄——单章里的爽点/钩子/悬念必须服务于本章 goal，不能是和主线无关的孤立段落
- 如果某段连续 300 字以上是环境、回忆、议论、心理独白而没有推进主线或制造看点，就是水文，必须删或改
- **密度是靠段落内的语义密度实现，不是靠把段落切碎**：
  - 叙事段（非对话）**必须 ≥ 40 字**——差不多是手机屏 2 行，低于这个数就是"一句动作 / 一句观察 / 一句反应各自一段"
  - 目标长度：叙事段 40-120 字（3-5 行手机屏），允许偶尔到 150 字讲一段连贯动作链
  - 对话段落不算入"短段"——它天然短，无需并段
  - **短段（<40 字）只在三个场景允许独立成段**：(1) 开场前 300 字里的反转金句，(2) 章末钩子最后一句，(3) 单章 ≤ 3 个"爆点短段"
  - **连续短段硬规则**：不允许 3 个及以上短段（<40 字）并列连排
  - 审核硬阈值：narrative 段里 60% 以上 <40 字 → 段落过碎 / 连续 3+ 短段并排 → 连续短段。触发即返工"""

    def _build_novel_style_section(self, context: Dict[str, Any]) -> str:
        """Layer 7: 小说风格要求 — 本书特定风格"""
        # 加载小说风格指南
        novel_id = context.get("novel_id")
        current_novel_style = self.get_novel_style(novel_id)
        novel_style = current_novel_style.get("style_analysis", {})
        protagonist_voice = novel_style.get("character_voice", {}).get("protagonist", {})
        protagonist_quotes = protagonist_voice.get("examples", [])
        quotes_text = "、".join(protagonist_quotes[:5]) if protagonist_quotes else ""

        writing_guidelines = current_novel_style.get("writing_guidelines", {})
        do_list = writing_guidelines.get("do", [])
        do_text = "\n".join([f"- {item}" for item in do_list[:8]]) if do_list else ""

        novel_name = current_novel_style.get("novel_name", "从斩妖除魔开始长生不死")
        protagonist_name = protagonist_voice.get("name", "沈仪")

        # 加载打斗场景分析
        fight_analysis = self.get_fight_scene_analysis(novel_id)
        fight_section = ""
        if fight_analysis:
            fight_data = fight_analysis.get("fight_scene_analysis", {})
            fight_guidelines = fight_data.get("writing_guidelines", {})
            fight_do = fight_guidelines.get("do", [])
            fight_dont = fight_guidelines.get("dont", [])
            protagonist_fight = fight_data.get("protagonist_fight_style", {})

            if fight_do or fight_dont:
                fight_section = "\n【打斗场景要求】\n"
                if fight_do:
                    fight_section += "必须做到：\n" + "\n".join([f"- {item}" for item in fight_do[:6]]) + "\n"
                if fight_dont:
                    fight_section += "不能做的事：\n" + "\n".join([f"- {item}" for item in fight_dont[:5]]) + "\n"

            # 主角战斗风格
            if protagonist_fight:
                fight_chars = protagonist_fight.get("characteristics", [])
                fight_dialogue = protagonist_fight.get("fight_dialogue", [])
                if fight_chars or fight_dialogue:
                    fight_section += f"\n【{protagonist_name}战斗风格】\n"
                    if fight_chars:
                        fight_section += "、".join(fight_chars[:4]) + "\n"
                    if fight_dialogue:
                        fight_section += f"战斗中的台词示例：{'、'.join(fight_dialogue[:3])}\n"

        # 高频过渡词警告
        overused = self.anti_patterns.get("overused_transition_words", {})
        overused_section = ""
        if overused:
            words = overused.get("words", [])
            if words:
                overused_section = "\n【高频过渡词 — 控制使用频率】\n"
                for w in words[:5]:
                    overused_section += f"- {w['word']}（全书出现{w['count']}次）：{w['limit']}，替代词：{'、'.join(w.get('alternatives', [])[:3])}\n"

        return f"""【小说风格要求】
这是《{novel_name}》风格的小说，需要体现以下特点：
1. 语言风格：现代口语化+古风混搭，短句为主（15-25字）
2. 叙事节奏：快节奏，不拖沓，每章有明确冲突和进展
3. 人物塑造：通过行动和对话展现性格，少用心理描写
4. 场景描写：简洁传神，点到为止，用感官细节营造氛围
5. 段落长度：平均26字，超短段为主（43%在20字以内），不要写大段
6. 对话密度：低（平均0.2%），叙述和动作描写为主，对话点到为止
7. 省略号：每章约10次，用于制造停顿和留白
8. 感叹号：每章约9次，用于关键情绪爆发点

【主角说话特点】
{protagonist_name}的说话风格：{quotes_text}
- 简短有力，不废话
- 现代思维吐槽
- 带痞气，不矫情
- 务实，关注实际利益

【写作必须做到】
{do_text}
{fight_section}
{overused_section}"""

    def _build_prohibitions_section(self) -> str:
        """Layer 8: 禁止项 — 硬性红线"""
        banned = self.anti_patterns.get("banned_phrases", [])
        banned_text = "、".join(banned) if banned else ""

        template_actions = self.anti_patterns.get("template_actions", [])
        template_actions_text = "、".join(template_actions) if template_actions else ""

        texture = self.anti_patterns.get("texture_details", {})
        texture_cats = texture.get("categories", {})
        texture_examples = []
        for cat_name, cat_items in texture_cats.items():
            texture_examples.extend(cat_items[:3])
        texture_text = "、".join(texture_examples[:10]) if texture_examples else ""

        return f"""【绝对不能做的事】
1. 不要用这些词汇：{banned_text}
2. 不要用这些模板动作：{template_actions_text}
3. 不要刻意首尾呼应
4. 不要堆砌微动作——一个有情绪的动作比五个无信息的物理动作更好
5. 不要用"没说话"作为所有场景的安全默认值——一章里"没说话"不超过两次
6. 不要每句台词都像刀子
7. 不要追求"电影感"
8. 不要做"面瘫主角"——面对冲突要有反应，可以怼回去、岔开、说废话、答非所问
9. 不要让所有事情"刚好"在同一秒发生——加入时间差和错位
10. 不要用无信息的物理微动作填充——状态融进动作，不要"做动作+逗号+解释"的流水账
11. 不要让叙述语气过于中性——叙述者不是摄像机，关键瞬间要有态度（比喻、拟声词、程度副词）
12. 不要用概括性描述写角色行为——'没答''看了他一眼''笑了笑'是无性格的默认值，要具体化为有性格的行为
13. 不要把对话写成直球问答——要有语气词、口语标记、具体化、态度注入，不要把话说完
14. 不要让动作力度扁平——关键瞬间加力度标记（狠狠、死死、猛的、直接、根本），拟声词强化冲击
15. 不要"做动作+逗号+状态"的流水账——状态融入动作主干，变成定语/状语

【对话要求——不是信息传递】
对话不是数据交换。人物说话时有情绪、有回避、有试探、有废话。
- "给了？" / "嗯。" ← 这是布尔值确认，不是对话
- 应该是："给了？" / "他没抬头。" 或者 "给了。多了。" 或者 "……给了。"
- 对话中允许答非所问、允许岔开、允许说一半不说了
- 不同角色有不同的说话节奏：有人啰嗦，有人惜字如金，有人爱打断

【场景要求——不是RPG跑图】
主角不是被操控的角色按坐标点触发NPC对话。
- 允许白跑一趟：到了地方没找到人、人不在、走错了
- 允许无目的的闲逛：路上买东西、看热闹、和陌生人闲聊
- 允许场景没有"收获"：不是每个场景都要解锁新信息
- 插入吃喝拉撒：吃饭、喝水、发呆、打瞌睡
- 不要按顺序打卡：A事件→B事件→C事件。让事件有重叠、有打断
- 信息不是NPC主动告知的，有时候是偷听到的、意外发现的、猜到的

【必须做到的事】
- 有的段写细，有的段只写一句话
- 允许废句
- 插入闲话、土笑话、发呆
- 人物不配合主题
- 有些细节不回收
- 紧急场景用紧凑句式
- 参考脏感细节：{texture_text}"""

    def _build_content_messages(
        self,
        chapter_no: int,
        context: Dict[str, Any],
        outline: str,
        user_instruction: str,
    ) -> list:
        """构建正文撰写的 messages 列表（分层提示词架构）"""
        context_text = self._format_context(context)

        # 分层构建 prompt
        sections = []

        # Layer 1: 创作宪法（14条原则）— 始终生效的脊梁
        sections.append(self._build_creative_constitution())

        # Layer 2: 写作铁律（15条规则）— 技术层面的硬约束
        sections.append(self._build_writing_craft_card())

        # Layer 3: 去 AI 味铁律（6条规则）— 从 InkOS 移植
        sections.append(self._build_anti_ai_iron_rules())

        # Layer 4: 代入感六支柱 — 场景设计框架
        sections.append(self._build_immersion_pillars())

        # Layer 5: 黄金三章纪律（仅前3章）
        golden_section = self._build_golden_opening_discipline(chapter_no)
        if golden_section:
            sections.append(golden_section)

        # Layer 6: 看点密集度硬指标
        sections.append(self._build_density_metrics())

        # Layer 7: 小说风格要求（现有）
        sections.append(self._build_novel_style_section(context))

        # Layer 8: 禁止项（现有，整合到分层结构中）
        sections.append(self._build_prohibitions_section())

        # 上下文信息
        if context_text and context_text != "无":
            sections.append(f"【上下文信息】\n{context_text}")

        system_prompt = "\n\n".join(filter(None, sections))

        # 用户指示段落（仅当有内容时插入）
        user_part = f"\n【用户指示】\n{user_instruction}\n" if user_instruction else ""

        return [
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"""请撰写第 {chapter_no} 章正文。

大纲：
{outline}
{user_part}
【大纲铁律 — 违反即废稿】
1. 正文中出现的事件必须来自大纲的"关键事件"，不得自行添加新事件
2. 角色行为必须与大纲"角色表现"一致，不得给人物加戏
3. 不得自行发明大纲未提及的新冲突、新角色、新转折
4. 大纲中的事件可以扩写、细化、合并，但不能跳过或替换
5. 如果大纲某处不够详细，你可以用合理的细节填充，但不能改变事件本质

你只是把大纲"拍成"正文，不是重新编剧。

【写作心态】
不要试图写得好。像在深夜跟朋友发语音讲故事一样写。不要检查自己，不要设计，不要服务主题。

直接输出正文，不要输出"好的"、"正文如下"等废话。
字数约 2400-2800 字，不要低于 2400 字。""")
        ]

    async def _write_content(
        self,
        chapter_no: int,
        context: Dict[str, Any],
        outline: str,
        user_instruction: str,
    ) -> Dict[str, Any]:
        """撰写正文（去 AI 味版，非流式）"""
        logger.info(f"撰写第 {chapter_no} 章正文")

        if not outline:
            return {"success": False, "operation": "write_content", "error": "缺少大纲内容"}

        messages = self._build_content_messages(chapter_no, context, outline, user_instruction)

        response = await self.content_llm.ainvoke(messages)
        content_text = response.content.strip()

        ai_smell_result = await self._check_ai_smell(content_text)

        return {
            "success": True,
            "operation": "write_content",
            "result": {
                "content": content_text,
                "word_count": len(content_text),
                "ai_smell_score": ai_smell_result.get("result", {}).get("ai_smell_score", 0)
            }
        }

    async def write_content_stream(
        self,
        chapter_no: int,
        context: Dict[str, Any],
        outline: str,
        user_instruction: str,
    ) -> AsyncIterator[str]:
        """流式撰写正文，逐 token yield"""
        logger.info(f"流式撰写第 {chapter_no} 章正文")

        if not outline:
            raise ValueError("缺少大纲内容")

        messages = self._build_content_messages(chapter_no, context, outline, user_instruction)

        async for chunk in self.content_llm.astream(messages):
            if chunk:
                yield chunk

    async def _check_ai_smell(self, content: str) -> Dict[str, Any]:
        """检测 AI 味"""
        logger.info(f"检测 AI 味，内容长度: {len(content)}")

        if not content:
            return {"success": False, "operation": "check_ai_smell", "error": "缺少内容"}

        # 构建禁用词列表（完整）
        banned = self.anti_patterns.get("banned_phrases", [])
        banned_text = "、".join(banned) if banned else "无"

        # 构建禁用结构
        structures = self.anti_patterns.get("banned_structures", [])
        structure_texts = [f"- {s['pattern']}：{s['reason']}（检测：{s.get('detection', '无')}）" for s in structures]
        structure_text = "\n".join(structure_texts)

        # 构建模板动作列表
        template_actions = self.anti_patterns.get("template_actions", [])
        template_actions_text = "、".join(template_actions) if template_actions else "无"

        # 构建深层结构模式
        deep_structures = self.anti_patterns.get("deep_structures", [])
        deep_texts = []
        for ds in deep_structures:
            deep_texts.append(f"- {ds['pattern']}：{ds['reason']}")
        deep_text = "\n".join(deep_texts) if deep_texts else "无"

        # 构建元层AI味检测项
        meta_patterns = self.anti_patterns.get("meta_ai_patterns", {}).get("patterns", [])
        meta_texts = []
        for mp in meta_patterns:
            meta_texts.append(f"- {mp['pattern']}：{mp['reason']}（检测：{mp.get('detection', '无')}）")
        meta_text = "\n".join(meta_texts) if meta_texts else "无"

        # 构建检测示例
        examples = self.ai_smell_examples.get("examples", [])
        example_texts = []
        for ex in examples[:4]:
            example_texts.append(
                f"AI版: {ex['ai_version']}\n问题类型: {ex['category']}\n分析: {ex['analysis']}"
            )
        examples_text = "\n\n".join(example_texts)

        prompt = self.build_prompt(context="无", user_instruction="检测 AI 味")

        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=f"""
请检测以下文字的 AI 味，逐句检查并给出评分。

【首先检查元层AI味（最重要）】
{meta_text}

【重点检查的 AI 味词汇】
{banned_text}

【重点检查的模板动作】
{template_actions_text}

【重点检查的结构性 AI 味】
{structure_text}

【重点检查的深层结构模式】
{deep_text}

【检测示例（参考判断标准）】
{examples_text}

文字内容：
{content}

请返回 JSON 格式：
{{
  "ai_smell_score": 0-100,
  "meta_issues": [
    {{
      "pattern": "元层AI味模式名称",
      "description": "具体表现",
      "severity": "高|中|低"
    }}
  ],
  "issues": [
    {{
      "sentence": "问题句子",
      "type": "过度修饰|陈词滥调|不自然对话|说教语气|情绪标签|模板动作|万能比喻|强行呼应|角色同质|节奏单调|解释欲过强|苦难标准化|信息全覆盖|描写密度均匀|比喻太标准|角色太理想化|人物语言男主化|作者意识过强|缺少偷懒感|文本太干净|信息太完整|情绪太压抑|NPC复读机|短句狂魔|样板戏渲染|苦难密度过高|作者存在感太强|有效细节过多|台词过于精准|人物功能性过强|影视感过强|RPG跑图叙事|没说话依赖|巧合触发器|机械微动作填充|其他",
      "reason": "为什么这是 AI 味",
      "suggestion": "如何改写"
    }}
  ],
  "overall": "总体评价"
}}""")
        ]

        response = await self.check_llm.ainvoke(messages)
        result = self._parse_json_response(response.content)

        return {"success": True, "operation": "check_ai_smell", "result": result}

    async def _humanize(self, content: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """去 AI 化改写"""
        logger.info(f"去 AI 化改写，内容长度: {len(content)}")

        if not content:
            return {"success": False, "operation": "humanize", "error": "缺少内容"}

        context_text = self._format_context(context)

        # 构建禁用词提示（完整列表）
        banned = self.anti_patterns.get("banned_phrases", [])
        banned_text = "、".join(banned) if banned else ""

        # 构建禁用开头/结尾/过渡词
        banned_openings = self.anti_patterns.get("banned_openings", [])
        banned_endings = self.anti_patterns.get("banned_endings", [])
        banned_transitions = self.anti_patterns.get("banned_transitions", [])

        # 构建改写示例（从 ai_smell_examples 中选取 5 个）
        examples = self.ai_smell_examples.get("examples", [])
        example_texts = []
        for ex in examples[:5]:
            example_texts.append(
                f"AI版: {ex['ai_version']}\n人写版: {ex['human_version']}\n改写要点: {ex['analysis']}"
            )
        examples_text = "\n\n".join(example_texts)

        # 构建模板动作禁用列表
        template_actions = self.anti_patterns.get("template_actions", [])
        template_actions_text = "、".join(template_actions) if template_actions else ""

        # 构建深层结构模式提示
        deep_structures = self.anti_patterns.get("deep_structures", [])
        deep_texts = []
        for ds in deep_structures:
            deep_texts.append(f"- {ds['pattern']}：{ds.get('fix', ds['reason'])}")
        deep_text = "\n".join(deep_texts)

        # 构建生活摩擦感示例
        texture = self.anti_patterns.get("texture_details", {})
        texture_cats = texture.get("categories", {})
        texture_examples = []
        for cat_name, cat_items in texture_cats.items():
            texture_examples.extend(cat_items[:3])
        texture_text = "、".join(texture_examples[:10]) if texture_examples else ""

        # 构建元层AI味提示
        meta_patterns = self.anti_patterns.get("meta_ai_patterns", {}).get("patterns", [])
        meta_texts = []
        for mp in meta_patterns:
            meta_texts.append(f"- {mp['pattern']}：{mp.get('fix', mp['reason'])}")
        meta_text = "\n".join(meta_texts)

        # 加载小说风格指南
        novel_id = context.get("novel_id")
        current_novel_style = self.get_novel_style(novel_id)
        novel_style = current_novel_style.get("style_analysis", {})
        protagonist_voice = novel_style.get("character_voice", {}).get("protagonist", {})
        protagonist_quotes = protagonist_voice.get("examples", [])
        quotes_text = "、".join(protagonist_quotes[:5]) if protagonist_quotes else ""
        novel_name = current_novel_style.get("novel_name", "从斩妖除魔开始长生不死")
        protagonist_name = protagonist_voice.get("name", "沈仪")

        prompt = self.build_prompt(context=context_text, user_instruction="去 AI 化改写")

        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=f"""
请将以下文字去 AI 化，让它更像《{novel_name}》的风格。

原文：
{content}

【小说风格要求】
这是《{novel_name}》风格的小说，需要体现以下特点：
1. 语言风格：现代口语化+古风混搭，短句为主（15-25字）
2. 叙事节奏：快节奏，不拖沓，每章有明确冲突和进展
3. 人物塑造：通过行动和对话展现性格，少用心理描写
4. 场景描写：简洁传神，点到为止，用感官细节营造氛围

【主角说话特点】
{protagonist_name}的说话风格：{quotes_text}
- 简短有力，不废话
- 现代思维吐槽
- 带痞气，不矫情
- 务实，关注实际利益

【改写要求——核心是制造不稳定】
1. 保留原意，改变表达
2. 删掉多余修饰，特别是这些词：{banned_text}
3. 不要用这些开头模式：{"、".join(banned_openings)}
4. 不要用这些结尾模式：{"、".join(banned_endings)}
5. 不要用这些过渡词：{"、".join(banned_transitions)}
6. 绝对不要使用这些模板动作：{template_actions_text}
7. 让对话更口语化、更有个性（不同角色不同说话方式）
8. 让描写更具体（用动作和细节代替形容词）
9. 让结尾更开放（不要说教）
10. 用短句打断长句，增加节奏感
11. 加入"噪音"和"杂质"，让场景更真实
12. 加入"脏感"细节（气味、触感、泥土感、身体不适），参考：{texture_text}
13. 删掉所有"他明白了"、"他意识到"、"他终于懂了"之类的总结句
14. 删掉所有作者解释（他心中...、他终于...），只留人物行为
15. 场景可以直接切走，不需要完整收束
16. 允许某些句子不好看
17. 把所有"没说话"改成具体反应——怼回去、岔开、说废话、答非所问，或写出沉默的温度
18. 把无信息的物理动作升级——状态融进动作，不要打补丁。"合上书"→"猛地掼上书"，"掏出地图"→"抖开那张揉得发皱的地图"
19. 如果场景像RPG跑图，插入无推动剧情的废动作（吃东西、发呆、闲聊）
20. 如果事件时机太巧，加入时间差——来早了、来晚了、错过了

【改写心态】
不要试图改得更好。像在跟朋友复述这个故事一样重新写。不要精心设计每一句。

【必须做的事】
- 打乱描写密度：有的段细写，有的段略过，有的段只写一个动作
- 删掉太标准的比喻，或改成很土的
- 给角色加冲动和毛躁，不是全程克制
- 加入废句："嗯。""就这样。""不知道。"
- 降低苦难浓度：插入闲话、土笑话、发呆、麻木
- 让人物不配合主题
- 台词不要每句都精准，允许含糊和没说完
- 紧急场景用紧凑句式，不要碎句流水账
- 删掉刻意的首尾呼应
- 有些细节不要回收
- 替换"没说话"——一章里不超过两次
- 打破巧合——不要让所有事情"刚好"在同一秒发生
- **注入叙述态度**：关键瞬间加比喻（跟鬼火似的、跟下饺子一样）、加拟声词（嗡、刺啦、嘎吱）、加态度词（跟特么闪电一样）、加程度副词（猛的、狠狠、死死、压根）
- **角色行为具体化**：'没答'→'没搭理他，自顾自的...'；'笑了笑'→'扯了扯嘴角，露了个比哭还难看的笑'；'打量他'→'眼睛跟扫描仪似的把他从头到脚过了一遍'
- **对话加层次**：加语气词（'是真不小'）、口语标记（'可没几个'）、具体化（'赴约'→'来我这儿喝茶'）、态度注入（'林岳那傻子''棋子罢了'）
- **动作力度对比**：关键动作加力度标记（狠狠、死死、猛的、直接、根本）。拟声词强化冲击（刺啦、嗡、嘎吱）
- **状态融入动作**：'端起茶杯'→'端起那杯凉透了的茶'；'绕了几条街'→'绕了好几条街'；'拐进巷子'→'七拐八拐的摸进了巷子'

【必须避免的】
{meta_text}

{deep_text}

【改写示例】
{examples_text}

直接输出改写后的文字，不要解释。""")
        ]

        response = await self.humanize_llm.ainvoke(messages)
        humanized_content = response.content.strip()

        # 检测改写后的 AI 味
        ai_smell_result = await self._check_ai_smell(humanized_content)

        return {
            "success": True,
            "operation": "humanize",
            "result": {
                "content": humanized_content,
                "word_count": len(humanized_content),
                "ai_smell_score": ai_smell_result.get("result", {}).get("ai_smell_score", 0)
            }
        }

    def _format_context(self, context: Dict[str, Any]) -> str:
        """格式化上下文信息"""
        parts = []

        # 世界观设定（从 DB 读取，包含修炼体系、地理、社会等）
        if context.get("world_settings"):
            settings = context["world_settings"][:10]
            settings_text = "\n".join([
                f"- [{s.get('category', '')}] {s.get('content', '')}"
                for s in settings
            ])
            parts.append(f"【世界观设定 — 必须遵守】\n{settings_text}")

        if context.get("characters"):
            chars = context["characters"][:5]
            chars_text = "\n".join([
                f"- {c.get('name', '')}: {c.get('base_identity', '')}（当前：{c.get('current_state', '')}）"
                for c in chars
            ])
            parts.append(f"【角色】\n{chars_text}")

        if context.get("recent_chapters"):
            chapters = context["recent_chapters"]
            # 取最后一章（上一章）的全文，用于衔接
            if chapters:
                prev = chapters[-1]
                prev_text = prev.get("content", "")
                if prev_text:
                    parts.append(f"【上一章全文 — 第{prev.get('chapter_no', '')}章 {prev.get('title', '')}】\n{prev_text}")
                else:
                    # fallback: 用摘要
                    parts.append(f"【上一章摘要 — 第{prev.get('chapter_no', '')}章】\n{prev.get('summary', '')}")

        if context.get("key_events"):
            events = context["key_events"][:5]
            events_text = "\n".join([
                f"- {e.get('summary', '')}（影响力：{e.get('impact_level', '')}）"
                for e in events
            ])
            parts.append(f"【关键事件】\n{events_text}")

        if context.get("foreshadowings"):
            fs = context["foreshadowings"][:5]
            fs_text = "\n".join([
                f"- {f.get('content', '')}（{f.get('status', '')}）"
                for f in fs
            ])
            parts.append(f"【伏笔】\n{fs_text}")

        if context.get("facts"):
            facts = context["facts"][:8]
            facts_text = "\n".join([
                f"- [{f.get('category', '')}] {f.get('item', '')}: {f.get('value', '')}"
                for f in facts
            ])
            parts.append(f"【已确认事实】\n{facts_text}")

        return "\n\n".join(parts) if parts else "无"

    def _parse_json_response(self, content: str) -> Dict[str, Any]:
        """解析 JSON 响应"""
        return parse_llm_json(content, default={"error": "JSON 解析失败", "raw": content})
