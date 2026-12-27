"""
Bilingual (Chinese / English) 5-stage prompt builders for Novak concept maps.

Each stage enforces a focused pedagogical contract aligned with Novak & Canas
(2008), Falke & Gurevych (2017), and Vossen et al. (2025):
1. Focus Analyzer: preserve the user's verbatim input, unique Level-0 root, 3-4 branches.
2. Parking Lot & Ranker: 14-24 concise noun concepts ranked across Levels 0-5.
3. Backbone Builder: top-down DAG propositions with specific dynamic verbs.
4. Cross-Link Synthesizer: 2-4 high-value adjacent-branch cross-links.
5. Critic & Refine: targeted repair from deterministic NetworkX diagnostics.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass

from agents.novak_concept_map.schema import (
    FocusBrief,
    NovakConcept,
    NovakGraphIR,
    NovakProposition,
    NovakValidationReport,
    TargetGradeKind,
)


@dataclass(frozen=True)
class BranchGroupSpec:
    """Planned thematic branch group returned by Stage 1."""

    group_id: str
    title: str
    scope: str


_GRADE_LABEL_ZH: dict[TargetGradeKind, str] = {
    "primary": "小学",
    "middle": "初中",
    "high": "高中",
    "university": "大学/专业",
    "general": "通用",
}

_GRADE_LABEL_EN: dict[TargetGradeKind, str] = {
    "primary": "Elementary School",
    "middle": "Middle School",
    "high": "High School",
    "university": "University / Specialist",
    "general": "General",
}


def is_zh_language(language: str) -> bool:
    """Return True when the target output language is Chinese."""
    return language.strip().lower().startswith("zh")


def _grade_persona_zh(target_grade: TargetGradeKind) -> str:
    """Select K-12 curriculum teacher persona or publication persona by grade."""
    if target_grade in ("primary", "middle", "high"):
        label = _GRADE_LABEL_ZH[target_grade]
        return (
            f"你是一位深耕中国【{label}】课程标准的一线骨干教师，"
            f"正在为{label}学生构建一幅准确、清晰、贴合教材的诺瓦克层级概念图"
        )
    return "你正在构建一幅出版级诺瓦克层级概念图"


def _grade_persona_en(target_grade: TargetGradeKind) -> str:
    """Select grade-calibrated English persona."""
    if target_grade in ("primary", "middle", "high"):
        label = _GRADE_LABEL_EN[target_grade]
        return (
            f"You are an experienced {label} curriculum teacher constructing a clear, "
            f"accurate, age-appropriate Novak hierarchical concept map for {label} students."
        )
    return "You are constructing a publication-grade Novak hierarchical concept map."


def _build_grade_rubric_zh(
    target_grade: TargetGradeKind,
    domain: str,
    subject_artifacts_hint: str,
) -> str:
    """Build grade-calibrated vocabulary and discipline expression guidance (Chinese)."""
    lines: list[str] = []
    if target_grade == "primary":
        lines.append(
            "- 【小学学段词汇红线】：全部概念必须使用小学教材中的直白、具象实体词"
            "（如根/茎/叶/花/果实/种子、生产者/消费者/分解者、杠杆/滑轮/斜面、时间/地点/人物/起因/经过/结果、基础英文动词原形/过去式）；"
            "严禁拔高引入初中以上或大学专业术语（如源库关系、维管运输、激素信号、机械利益、功的原理、黄白交角、沙罗周期、冗余路径、负反馈调节、时态系统与时间维度）；"
            "严禁在概念盒中使用抽象学术套壳词（体系/机制/整合/建构/框架/耦合/闭环/维度/范式/视角）。"
        )
    elif target_grade == "middle":
        lines.append(
            "- 【初中学段词汇红线】：严格对齐中国义务教育课标与中考高频术语、必考条件与规律"
            "（如 u>2f 倒立缩小实像、体循环/肺循环、化学方程式配平、原子数目不变、公民基本权利与义务）；"
            "严禁引入大学本科/研究生专业术语（如薄透镜近似、近轴光线、像差、通气/血流匹配、碳酸氢盐运输、制宪权、规范位阶、合宪性审查、规范互构性）；"
            "尽量直呼教材实体词，抽象套壳词（体系/机制/整合/框架/耦合/维度）全图不超过 2 个。"
        )
    elif target_grade == "high":
        lines.append(
            "- 【高中学段词汇规范】：严格对齐普通高中课程标准术语、定量公式与核心机理"
            "（如勒夏特列原理、平衡常数K、ATP与NADPH、导数f'(x)、条件概率），"
            "避免空洞的学术套壳黑话（体系/机制/整合/框架/耦合/维度全图不超过 3 个）。"
        )

    domain_lower = domain.lower()
    if any(k in domain for k in ("数学", "物理", "化学")) or any(k in domain_lower for k in ("math", "physic", "chem")):
        lines.append(
            "- 【理科表达式】：在关键概念或实例中自然融入核心公式、符号或判别条件"
            "（保持 16 字内，如 y=ax²+bx+c、u>2f 成缩小实像、F=ma、I=U/R、1/2+1/3=5/6），避免空泛文字描述。"
        )
    elif "英语" in domain or "english" in domain_lower:
        lines.append(
            "- 【英语学科双语要求】：语法结构或实例节点必须包含真实英文词形、语法标记或极短英文例句"
            "（如 to do 不定式、doing 动名词、plays / played、The book is read），严禁全中文空谈语法！"
        )
    elif any(k in domain for k in ("语文", "历史", "地理", "道法", "道德", "政治")):
        lines.append(
            "- 【人文社科实体化】：优先保留课标核心篇目、历史事件原名、地理实体或生活化权利事例"
            "（如洋务运动、戊戌变法、辛亥革命、新文化运动、长江三峡、依法纳税），切忌把经典事件抽象改写成空洞短语。"
        )

    if subject_artifacts_hint.strip():
        lines.append(f"- 【本题特色元素】：{subject_artifacts_hint.strip()}")

    return "\n".join(lines)


def _build_grade_rubric_en(
    target_grade: TargetGradeKind,
    domain: str,
    subject_artifacts_hint: str,
) -> str:
    """Build grade-calibrated vocabulary guidance (English)."""
    lines: list[str] = []
    if target_grade == "primary":
        lines.append(
            "- [Elementary Vocabulary Guard]: Use plain, everyday elementary textbook terms; "
            "strictly forbid high-school or university jargon and abstract meta-wrappers "
            "(framework/mechanism/paradigm/coupling)."
        )
    elif target_grade == "middle":
        lines.append(
            "- [Middle-School Vocabulary Guard]: Align strictly with middle-school curriculum terms "
            "and canonical conditions/rules; forbid university/graduate-level jargon."
        )
    elif target_grade == "high":
        lines.append(
            "- [High-School Vocabulary Guard]: Align with high-school curriculum terms and key formulas; "
            "avoid inflated abstract wrapper jargon."
        )
    if subject_artifacts_hint.strip():
        lines.append(f"- [Subject Artifacts]: {subject_artifacts_hint.strip()}")
    if domain and not lines:
        lines.append(f"- [Discipline Focus]: Stay grounded in canonical {domain} terminology.")
    return "\n".join(lines)


def _truncate_reference(reference_text: str | None, max_chars: int = 4000) -> str:
    """Trim optional reference material to a safe prompt window."""
    if not reference_text:
        return ""
    cleaned = reference_text.strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return f"{cleaned[:max_chars]}\n...[truncated]"


def build_focus_analyzer_prompt(
    user_prompt: str,
    *,
    language: str,
    reference_text: str | None = None,
) -> str:
    """Build Stage 1 prompt to analyze the focus question and plan branches."""
    ref_block = _truncate_reference(reference_text)
    if is_zh_language(language):
        ref_section = f"\n参考材料（优先据此界定知识范围）：\n{ref_block}\n" if ref_block else ""
        return (
            "你是一位精通诺瓦克（Joseph D. Novak）层级概念图理论的学科知识建模专家。\n"
            "现在执行【第 1 阶段：焦点问题解析与分支规划】。\n\n"
            f"用户输入：{user_prompt}\n"
            f"{ref_section}\n"
            "请严格完成以下任务并只输出合法 JSON：\n"
            "1. focus_question：【必须原样保留】请一字不差地原样复制上方「用户输入」作为 focus_question"
            "（保持原有措辞、语序和标点，严禁改写、扩写、润色、自行补加或删除问号，也绝不允许替换成另一个问题）；"
            "请完全忠实于用户输入的原始内容来确定根概念、必含核心词和知识分支，切勿擅自更改焦点问题或偏离用户意图。\n"
            "2. root_concept：确定最宏观、最具包容性的唯一顶层核心概念（Level 0），必须是 2-8 字的精炼名词短语，不要句子或标点。\n"
            "3. domain：简短学科领域名称（如“小学科学”“语文”“数学”“英语”“物理”“化学”“生物”“历史”“地理”“道德与法治”“思想政治”“计算机科学”）。\n"
            '4. target_grade：严格从 "primary"（小学）、"middle"（初中）、"high"（高中）、"university"（大学/专业）、"general"（通用）中选一：\n'
            "   - 若用户输入明确提及学段/年级，按明示学段填写；\n"
            "   - 若未明示，请依据中国中小学课程标准判定该知识点的核心教学学段（如“水的三态变化/简单机械/食物链/记叙文六要素/分数四则运算/四种基本时态”→ primary；"
            "“凸透镜成像/欧姆定律/质量守恒定律/全等三角形/血液循环/宪法与公民权利/中国地形与气候”→ middle；"
            "“勒夏特列原理/导数应用/减数分裂/非谓语动词/气压带风带/唯物辩证法矛盾观”→ high；大学科研或通用主题 → university 或 general）。\n"
            "5. must_include_concepts：提炼 3-6 个正图中【必须原样保留、不可被抽象改写或遗漏】的核心实体概念词（2-8 字），"
            "优先抓取焦点问题中明确点名的实体概念以及该学段课标最核心的必学名词"
            '（例：“记叙文六要素”→ ["时间","地点","人物","起因","经过","结果"]；'
            '“不定式、动名词和分词”→ ["不定式","动名词","分词"]；'
            '“光合作用与细胞呼吸”→ ["光合作用","细胞呼吸"]；'
            '“中国近代化探索”→ ["洋务运动","戊戌变法","辛亥革命","新文化运动"]；'
            '“食物链和食物网”→ ["生产者","消费者","分解者"]）。\n'
            "6. subject_artifacts_hint：一句话说明本题最应融入的可写进概念框的真实元素"
            "（如具体公式 E=nΔΦ/Δt、具体算式 1/2+1/3=5/6、无句号英文短例句 He plays / He played、具体历史事件或地名；"
            "切勿要求“示意图/对比图/分布图/总反应式”这类抽象元名称，英文短句不要带句末句号；无特殊需求填空字符串）。\n"
            "7. branch_groups：规划 3-4 个互补的知识主分支（按从左到右逻辑递进顺序排列，使容易产生跨分支联系的分支尽量相邻）。\n"
            "   每个分支含：\n"
            "   - id：简短英文 snake_case 标识（不能叫 root）\n"
            "   - title：中文分支标题\n"
            "   - scope：一句话说明该分支涵盖的子机制或维度\n\n"
            "严格输出以下 JSON 格式（不要 Markdown 解释文字）：\n"
            "{\n"
            '  "original_query": "...",\n'
            '  "focus_question": "...",\n'
            '  "root_concept": "...",\n'
            '  "domain": "...",\n'
            '  "target_grade": "middle",\n'
            '  "must_include_concepts": ["核心词1", "核心词2", "核心词3"],\n'
            '  "subject_artifacts_hint": "...",\n'
            '  "language": "zh",\n'
            '  "branch_groups": [\n'
            '    {"id": "branch_a", "title": "...", "scope": "..."}\n'
            "  ]\n"
            "}"
        )

    ref_section = f"\nReference material (ground scope in this text):\n{ref_block}\n" if ref_block else ""
    return (
        "You are an expert in Joseph D. Novak hierarchical concept mapping and knowledge modeling.\n"
        "Execute [Stage 1: Focus Question Analysis & Branch Planning].\n\n"
        f"User input: {user_prompt}\n"
        f"{ref_section}\n"
        "Complete these tasks and output ONLY valid JSON:\n"
        "1. focus_question: [VERBATIM ONLY] Copy the exact 'User input' above character-for-character as "
        "focus_question (keep the user's exact wording and punctuation; NEVER rephrase, expand, polish, "
        "add/remove question marks, or rewrite it into a different question). Ground the root concept, "
        "must-include concepts, and branches strictly in what the user actually entered.\n"
        "2. root_concept: Pick ONE most inclusive top-level root concept (Level 0) as a concise noun "
        "phrase (1-4 words, no sentence punctuation).\n"
        "3. domain: Concise discipline name (e.g. 'Earth Science', 'Biology', 'Education').\n"
        "4. target_grade: Choose one of 'primary', 'middle', 'high', 'university', or 'general' matching the "
        "intended audience or K-12 curriculum level of the topic.\n"
        "5. must_include_concepts: List 3-6 essential concrete terms directly named in the focus question or "
        "canonical curriculum that MUST appear explicitly in the map (never abstracted away).\n"
        "6. subject_artifacts_hint: One brief line noting key formulas, grammar forms, "
        "or concrete examples to include.\n"
        "7. branch_groups: Plan 3-4 complementary thematic branches ordered left-to-right so branches "
        "that naturally interact are placed adjacent to one another.\n"
        "   Each item has:\n"
        "   - id: short ASCII snake_case slug (never 'root')\n"
        "   - title: concise branch title\n"
        "   - scope: one-sentence summary of what this branch covers\n\n"
        "Return strictly this JSON structure (no extra prose):\n"
        "{\n"
        '  "original_query": "...",\n'
        '  "focus_question": "...",\n'
        '  "root_concept": "...",\n'
        '  "domain": "...",\n'
        '  "target_grade": "general",\n'
        '  "must_include_concepts": ["Key Term 1", "Key Term 2"],\n'
        '  "subject_artifacts_hint": "...",\n'
        '  "language": "en",\n'
        '  "branch_groups": [\n'
        '    {"id": "branch_a", "title": "...", "scope": "..."}\n'
        "  ]\n"
        "}"
    )


def build_parking_lot_prompt(
    brief: FocusBrief,
    branch_specs: list[BranchGroupSpec],
    *,
    reference_text: str | None = None,
) -> str:
    """Build Stage 2 prompt to generate a ranked, deduplicated concept pool."""
    ref_block = _truncate_reference(reference_text, max_chars=3000)
    branches_json = json.dumps(
        [{"id": b.group_id, "title": b.title, "scope": b.scope} for b in branch_specs],
        ensure_ascii=False,
        indent=2,
    )

    if is_zh_language(brief.language):
        ref_section = f"\n参考材料：\n{ref_block}\n" if ref_block else ""
        grade_label = _GRADE_LABEL_ZH.get(brief.target_grade, "通用")
        grade_rubric = _build_grade_rubric_zh(
            brief.target_grade,
            brief.domain,
            brief.subject_artifacts_hint,
        )
        grade_section = f"\n学段与学科表达硬性契约：\n{grade_rubric}\n" if grade_rubric else ""
        must_include_section = ""
        if brief.must_include_concepts:
            terms_str = "、".join(brief.must_include_concepts)
            must_include_section = (
                f"必含核心概念原词（必须全部以原词或含原词的清晰短语进入 concepts，严禁遗漏或抽象改写）：{terms_str}\n"
            )
        return (
            f"{_grade_persona_zh(brief.target_grade)}，现在执行【第 2 阶段：概念池生成与抽象度分层】。\n\n"
            f"焦点问题：{brief.focus_question}\n"
            f"唯一根概念（Level 0）：{brief.root_concept}\n"
            f"学科领域：{brief.domain or '通用'} | 目标学段：{grade_label}\n"
            f"{must_include_section}"
            f"规划主分支（按从左到右顺序）：\n{branches_json}\n"
            f"{grade_section}"
            f"{ref_section}\n"
            "请严格遵守以下诺瓦克建图规范：\n"
            "1. 总概念数量严格控制在 14 到 18 个之间（含根概念 c1），画面清透舒展，切忌贪多堆砌。\n"
            "2. 概念 id 统一编号为 c1, c2, c3, ...，其中 c1 必须是根概念且 level=0, branch_group='root'。\n"
            "3. 其余概念按抽象度均衡分布到 level 1 至 level 4（必要时到 level 5），形成饱满的金字塔层次（严禁把超过 7 个概念全部堆在同一个 level 形成极扁长条！）：\n"
            "   - level 1：3-4 个高阶核心概念（各主分支入口，每个分支均衡承载 3-5 个下位概念）；\n"
            "   - level 2：4-7 个中层核心机制、结构或维度概念；\n"
            "   - level 3：4-6 个次级过程、条件或细分子概念；\n"
            "   - level 4-5：2-4 个底层结果或真实具体实例（实例的 level 紧跟其父概念下一层即可，不要凭空跳空层）。\n"
            "4. 【真实具体实例铁律（严禁假实例！）】：\n"
            "   - 全图必须包含 1 到 3 个真实、具体的实例节点（node_type='example'）；\n"
            "   - 严禁生成毫无教学价值的「占位符/假实例」：绝不允许出现以“实例、示例、案例、案例分析、例题、例句、例句对比、事例、模型求解、示意图、对比图、分布图、总反应式”结尾，"
            "或形如“具体案例/典型例句/具体事件意象/实际建模求解”的空壳标签！\n"
            "   - 真实例写法示范：数学写具体算式/函数/图形（如 1/2+1/3=5/6、y=x²-2x+1、3-4-5直角三角形、掷骰子）；"
            "理化生/科学写具体物体/器材/物质/化学方程式（如 撬棍、照相机、Cu-Zn原电池、6CO₂+6H₂O→C₆H₁₂O₆+6O₂、2H₂+O₂点燃→2H₂O）；"
            "英语写具体英文词形或极短无标点短语（如 plays / played、to study / swimming、The book is read，末尾不要加句号）；"
            "语文/史地政写具体篇目、历史事件、地名或生活权利事例（如 《背影》、京师大学堂、长江三峡、依法纳税）。\n"
            "5. 每个概念 label 必须是 2-12 字（英文 1-6 词）的精炼名词/名词短语（允许含简短公式或英文词形），严禁出现整句、动词长句或句号/问号/感叹号/分号（英文短例句也绝不加句末句号 `.`）；"
            "小数点（如 23.5°）允许；也不要把性质相反的条件强行打包到同一个概念盒（例如“温度”影响平衡常数K而“催化剂”不影响，二者不可合框去连平衡常数）。\n"
            "6. 同义概念必须合并为同一个唯一节点（不得重复出现相同概念），被合并的近义词可写入 variants。\n"
            "7. 另提供 3-5 个未入主图但值得延伸的候选词放入 parking_lot。\n\n"
            "只输出合法 JSON：\n"
            "{\n"
            '  "branch_order": ["branch_a", "branch_b", "..."],\n'
            '  "concepts": [\n'
            "    {\n"
            '      "id": "c1",\n'
            f'      "label": "{brief.root_concept}",\n'
            '      "level": 0,\n'
            '      "branch_group": "root",\n'
            '      "node_type": "concept",\n'
            '      "variants": []\n'
            "    }\n"
            "  ],\n"
            '  "parking_lot": ["候选概念1", "候选概念2"]\n'
            "}"
        )

    ref_section = f"\nReference material:\n{ref_block}\n" if ref_block else ""
    grade_label_en = _GRADE_LABEL_EN.get(brief.target_grade, "General")
    grade_rubric_en = _build_grade_rubric_en(
        brief.target_grade,
        brief.domain,
        brief.subject_artifacts_hint,
    )
    grade_section_en = f"\nGrade & discipline rubric:\n{grade_rubric_en}\n" if grade_rubric_en else ""
    must_include_en = (
        f"Must-include core concepts (preserve verbatim or as clear core terms): "
        f"{', '.join(brief.must_include_concepts)}\n"
        if brief.must_include_concepts
        else ""
    )
    return (
        f"{_grade_persona_en(brief.target_grade)}\n"
        "Execute [Stage 2: Concept Parking Lot & Abstraction Ranking].\n\n"
        f"Focus question: {brief.focus_question}\n"
        f"Unique root concept (Level 0): {brief.root_concept}\n"
        f"Domain: {brief.domain or 'General'} | Target Grade: {grade_label_en}\n"
        f"{must_include_en}"
        f"Planned branches (left-to-right order):\n{branches_json}\n"
        f"{grade_section_en}"
        f"{ref_section}\n"
        "Follow these strict Novak rules:\n"
        "1. Select 14 to 18 high-value concepts in total (including root c1) so the map stays crisp and uncluttered.\n"
        "2. Use sequential ids c1, c2, c3, ... where c1 MUST be the root concept with level=0 "
        "and branch_group='root'.\n"
        "3. Distribute subordinate concepts across levels 1 to 4 (or 5 when warranted), ensuring every "
        "broader system/container always has a strictly smaller level number than its sub-components:\n"
        "   - level 1: 3-4 broad anchor concepts (branch heads or core hubs)\n"
        "   - levels 2-3: intermediate mechanisms, structures, processes, and conditions\n"
        "   - levels 4-5: specific outcomes plus 1-3 REAL concrete examples (node_type='example')\n"
        "4. Real concrete examples ONLY: include 1-3 genuine examples (e.g., actual formula, named object, "
        "real historical event, or short sample sentence). NEVER write meta-placeholder labels like "
        "'Typical Example', 'Case Study 1', or 'Sample Problem'.\n"
        "5. Every concept label must be a concise noun phrase (1-5 words). Never write full "
        "sentences or sentence punctuation (. ? ! ;); decimals like 23.5° are allowed.\n"
        "6. Deduplicate synonyms so every concept appears at most once; store merged synonyms in variants.\n"
        "7. Provide 3-5 extra unplaced concepts in parking_lot.\n\n"
        "Output ONLY valid JSON:\n"
        "{\n"
        '  "branch_order": ["branch_a", "branch_b", "..."],\n'
        '  "concepts": [\n'
        "    {\n"
        '      "id": "c1",\n'
        f'      "label": "{brief.root_concept}",\n'
        '      "level": 0,\n'
        '      "branch_group": "root",\n'
        '      "node_type": "concept",\n'
        '      "variants": []\n'
        "    }\n"
        "  ],\n"
        '  "parking_lot": ["Extra Concept 1", "Extra Concept 2"]\n'
        "}"
    )


def _format_concepts_table(concepts: list[NovakConcept]) -> str:
    """Format ranked concepts compactly by level for downstream prompts."""
    by_level: dict[int, list[NovakConcept]] = defaultdict(list)
    for concept in concepts:
        by_level[concept.level].append(concept)
    lines: list[str] = []
    for level in sorted(by_level.keys()):
        items = ", ".join(f"{c.id}='{c.label}' [branch={c.branch_group}, type={c.node_type}]" for c in by_level[level])
        lines.append(f"Level {level}: {items}")
    return "\n".join(lines)


def build_backbone_prompt(
    brief: FocusBrief,
    concepts: list[NovakConcept],
) -> str:
    """Build Stage 3 prompt to wire the top-down hierarchical DAG backbone."""
    concepts_text = _format_concepts_table(concepts)

    if is_zh_language(brief.language):
        grade_label = _GRADE_LABEL_ZH.get(brief.target_grade, "通用")
        return (
            f"{_grade_persona_zh(brief.target_grade)}，现在执行【第 3 阶段：自上而下层级主干命题构建】。\n\n"
            f"焦点问题：{brief.focus_question}\n"
            f"学科领域：{brief.domain or '通用'} | 目标学段：{grade_label}\n"
            f"已分层的概念列表：\n{concepts_text}\n\n"
            "请将上述【全部概念】连接成一个无环、全连通、事实严谨、精炼清爽的自上而下知识主干骨架，严格遵守：\n"
            "1. 精炼覆盖、根可达、无空壳：所有非根概念必须能从 c1 沿有向边向下到达（严禁出现脱离 c1 的悬浮子树）；"
            "每个 level 1 顶层概念必须直接连自 c1 且至少向下展开 1 个子概念（严禁 0 出度空壳分支）；"
            "除 c1 外每个概念原则上只连 1 条（最多 2 条）同一分支上一层的骨干入边（优先相邻层 Δlevel=1，避免跨多层长直线穿模），"
            "主干总命题数控制在【概念数 ~ 概念数+3】之间；跨分支联系留到下一阶段专门构建。\n"
            "2. 严格核对 level 数值（严禁出错！）：每条 layout_hint='vertical' 的命题必须严格满足 level(from_concept) < level(to_concept)！\n"
            "   输出前请逐条核对两端概念的 Level 数字；如果确实需要连接两个同一 Level 的相邻概念构成紧密定义链（如“概念 → 连接词 → 命题”），"
            "必须将 layout_hint 设为 'horizontal_chain'（全图最多 1-2 条），严禁输出同层或反向的 'vertical' 边。\n"
            "3. 禁止退化：禁止所有节点都直接挂在 c1 下的星型图，也禁止没有分支的单链条。\n"
            "4. 【因果方向防倒置与学科事实铁律（教学红线！）】：\n"
            "   - 输出前必须逐条顺读「[from_concept] + linking_phrase + [to_concept]」检查科学事实与因果方向：\n"
            "     * 若上层是「原因/机制」、下层是「现象/结果」，才用施动词（如“驱动”“引发”“造成”“生成”）；\n"
            "     * 若上层是「现象/结果」、下层是「成因/条件」，向下连线**必须使用溯因词**（如“取决于”“源于”“受控于”“依赖于”），"
            "严禁用“驱动/导致”把因果画反（例如绝不能写“气压带季节移动 —驱动→ 太阳直射点移动”或“阶梯地势阻挡气流 —驱动→ 青藏高原隆起”）；\n"
            "   - 严守学科核心事实（如催化剂不改变化学平衡常数K、安培定则判电流磁场而右手定则判切割磁感线感应电流、原子数目不变决定配平系数、地球自转产生地方时与地转偏向力）；\n"
            "   - 连接词“例如 / 如 / 举例”**仅限**用于「抽象类别/规律 → 真实具体个体/事例（通常指向 type=example 节点）」，"
            "严禁把时序后继步骤（如传粉受精→种子萌发）或解题方法（如一词多义→语境定词义）误标为“例如”！\n"
            "5. 精准动词连接词：\n"
            "   - linking_phrase 限 2-8 个汉字，必须含明确动词或因果/功能谓词（如“取决于”“驱动”“转化为”“依赖于”“促进”“生成”“调控”“例如”）；\n"
            "   - 若使用介词框式短语（如“为……提供”“由……主导”“对……产生影响”），**必须保留中间省略号“……”**代表目标概念槽位，"
            "严禁漏掉“……”写成残缺语病（如“为确立提供思想基础”“为提供社会基础”），更推荐直接用通顺顺读谓词（如“提供思想基础给”“促成”“受控于”）；\n"
            "   - 严禁使用空泛废词：有关、相关、有关系、联系、关系、和、与、以及、的；\n"
            "   - 避免反复滥用“包括/包含”（全图最多出现 2 次），动态因果/过程类命题（proposition_type='dynamic'）占比必须 >= 60%。\n"
            "6. 共享连接词意识（前提：逻辑同向！）：当同一个上位概念以**完全相同的逻辑方向**指向多个同级下位概念（1:N），或多个同级概念以相同关系"
            "共同指向同一目标（N:1）时，才复用完全相同的 linking_phrase 文字；"
            "严禁为凑共享折叠把正面推动因素和负面阻碍因素强行混绑到同一个动词（如“受制于”）下！\n"
            "7. from_concept 和 to_concept 必须严格填写概念 id（如 'c1'、'c4'），不得编造未列出的 id。\n\n"
            "只输出合法 JSON：\n"
            "{\n"
            '  "propositions": [\n'
            "    {\n"
            '      "from_concept": "c1",\n'
            '      "linking_phrase": "取决于",\n'
            '      "to_concept": "c2",\n'
            '      "proposition_type": "dynamic",\n'
            '      "layout_hint": "vertical"\n'
            "    }\n"
            "  ]\n"
            "}"
        )

    return (
        f"{_grade_persona_en(brief.target_grade)}\n"
        "Execute [Stage 3: Hierarchical Top-Down Backbone Construction].\n\n"
        f"Focus question: {brief.focus_question}\n"
        f"Ranked concepts:\n{concepts_text}\n\n"
        "Wire ALL listed concepts into a clean, concise, factually accurate connected acyclic top-down backbone:\n"
        "1. Sparse full coverage, zero orphans: give each non-root concept 1 (at most 2) incoming backbone edge "
        "within its own branch; keep total backbone propositions around N to N+3 "
        "(leave cross-branch links for Stage 4).\n"
        "2. Verify level numbers strictly: EVERY 'vertical' proposition MUST satisfy "
        "level(from_concept) < level(to_concept). "
        "Double-check the Level numbers before emitting each edge! Only for a tight same-level definition chain "
        "(e.g. Concepts -> Linking Words -> Propositions), set layout_hint='horizontal_chain' (max 2 edges total); "
        "NEVER output a same-level or upward 'vertical' edge.\n"
        "3. No degeneration: never attach everything radially to c1 (Spoke) and never form a single branchless chain.\n"
        "4. Causal direction & factual accuracy guard:\n"
        "   - Read every triple '[from_concept] + linking_phrase + [to_concept]' aloud before emitting.\n"
        "   - When an upper node is an EFFECT and a lower node is its CAUSE, use causal-attribution verbs "
        "('depends on', 'is driven by', 'results from'), NEVER inverted active verbs ('drives', 'causes').\n"
        "   - Reserve 'e.g.' / 'for example' strictly for category -> concrete example "
        "(never chronological next steps or methods).\n"
        "5. Precise verb linking phrases:\n"
        "   - Keep linking_phrase to 1-4 words with specific verbs/predicates.\n"
        "   - NEVER use vague banned phrases: related to, relates to, associated with, "
        "connected to, and, or, about.\n"
        "   - Avoid overusing 'includes'/'contains' (at most twice); "
        "at least 60% must be dynamic (proposition_type='dynamic').\n"
        "6. Shared linking phrase discipline (same logical polarity only): reuse the EXACT same "
        "linking_phrase for 1:N / N:1 siblings ONLY when every target shares the exact same factual "
        "polarity (never mix positive drivers with inhibitors under one verb).\n"
        "7. Use ONLY exact concept ids (c1, c2, ...) for from_concept and to_concept.\n\n"
        "Output ONLY valid JSON:\n"
        "{\n"
        '  "propositions": [\n'
        "    {\n"
        '      "from_concept": "c1",\n'
        '      "linking_phrase": "is comprised of",\n'
        '      "to_concept": "c2",\n'
        '      "proposition_type": "static",\n'
        '      "layout_hint": "vertical"\n'
        "    }\n"
        "  ]\n"
        "}"
    )


def format_propositions_as_sentences(
    concepts: list[NovakConcept],
    propositions: list[NovakProposition],
) -> str:
    """Render propositions into numbered human-readable sentences for LLM audit."""
    label_by_id = {concept.id: concept.label for concept in concepts}
    lines: list[str] = []
    for idx, prop in enumerate(propositions, start=1):
        src_label = label_by_id.get(prop.from_concept, prop.from_concept)
        tgt_label = label_by_id.get(prop.to_concept, prop.to_concept)
        tag = "CROSS-LINK" if prop.is_cross_link else prop.layout_hint
        lines.append(
            f"{idx}. [{prop.from_concept}:{src_label}] --({prop.linking_phrase})--> "
            f"[{prop.to_concept}:{tgt_label}] ({prop.proposition_type}, {tag})"
        )
    return "\n".join(lines)


def build_cross_links_prompt(
    brief: FocusBrief,
    concepts: list[NovakConcept],
    branch_order: list[str],
    backbone_props: list[NovakProposition],
) -> str:
    """Build Stage 4 prompt to synthesize 2-4 high-value cross-branch links."""
    by_branch: dict[str, list[NovakConcept]] = defaultdict(list)
    for concept in concepts:
        by_branch[concept.branch_group].append(concept)

    ordered_groups = ["root", *[g for g in branch_order if g != "root"]]
    for group in by_branch:
        if group not in ordered_groups:
            ordered_groups.append(group)

    branch_lines: list[str] = []
    for group in ordered_groups:
        members = sorted(by_branch.get(group, []), key=lambda item: (item.level, item.id))
        if not members:
            continue
        formatted = ", ".join(f"{c.id}='{c.label}'(L{c.level})" for c in members)
        branch_lines.append(f"- {group}: {formatted}")
    branches_summary = "\n".join(branch_lines)
    existing_sentences = format_propositions_as_sentences(concepts, backbone_props)

    if is_zh_language(brief.language):
        return (
            "你正在完善一幅诺瓦克层级概念图，现在执行【第 4 阶段：跨分支交叉连接挖掘】。\n\n"
            f"焦点问题：{brief.focus_question}\n"
            f"各分支概念分布（按画布从左到右排列）：\n{branches_summary}\n\n"
            f"已有主干命题：\n{existing_sentences}\n\n"
            "请跳出单一分支内部，在不同非 root 分支之间精挑细选 2 到 3 条【最高含金量交叉连接】（宁缺毋滥，不要超过 4 条）：\n"
            "1. 必须连接两个不同 branch_group（且都不是 root、level >= 1）的概念。\n"
            "2. 空间亲和性优先（防乱线关键！）：优先连接上方列表中【直接相邻】的两个分支之间、且层级差不超过 1-2 层的概念；"
            "避免横穿整个画布最左端到最右端的长斜线（除非是一条从底层指向高层的经典反馈边）。\n"
            "3. 禁止重复已有 (from_concept, to_concept) 边，禁止使用空泛连接词（有关/相关/联系/和/与）。\n"
            "4. 【宁缺毋滥、严禁幻觉跨链】：每条跨链必须有教科书级真实因果/条件/转化机理支撑，且顺读「[from] + linking_phrase + [to]」"
            "因果方向绝对正确、无事实硬伤；绝不允许为了凑数把两个并列结果错连成“反馈影响”，或把无直接制约关系的语法/知识点硬拉连线！\n"
            "5. 优先动态机制关系（按当前学科准确选词，如“共同决定”“调节”“抑制”“依赖于”“提供条件给”“为……提供基础”“反馈影响”），"
            "若使用“为/由/对/向/把”等框式连接词必须带“……”（如“为……提供制度前提”，严禁写成缺省宾语的“为确立提供制度前提”或“为提供社会基础”），每条附简短 rationale。\n\n"
            "只输出合法 JSON：\n"
            "{\n"
            '  "cross_links": [\n'
            "    {\n"
            '      "from_concept": "c5",\n'
            '      "linking_phrase": "提供能量给",\n'
            '      "to_concept": "c9",\n'
            '      "proposition_type": "dynamic",\n'
            '      "rationale": "揭示光反应产物如何驱动暗反应碳固定"\n'
            "    }\n"
            "  ]\n"
            "}"
        )

    return (
        "You are refining a Novak hierarchical concept map.\n"
        "Execute [Stage 4: Cross-Branch Cross-Link Synthesis].\n\n"
        f"Focus question: {brief.focus_question}\n"
        f"Concepts by branch (left-to-right canvas order):\n{branches_summary}\n\n"
        f"Existing backbone propositions:\n{existing_sentences}\n\n"
        "Look ACROSS distinct non-root branches and synthesize 2 to 3 highest-insight cross-links "
        "(never more than 4):\n"
        "1. Each cross-link MUST connect two concepts in different branch_groups (neither 'root', both level >= 1).\n"
        "2. Spatial affinity first (keeps straight-line layout clean): strongly prefer connecting ADJACENT branches "
        "within 1-2 hierarchy levels; avoid long diagonal cuts across non-adjacent branches "
        "(except at most 1 upward feedback link).\n"
        "3. Never duplicate an existing (from_concept, to_concept) pair, and never use banned vague phrases "
        "(related to / associated with / and).\n"
        "4. Factually grounded only (never hallucinate): every cross-link must represent a genuine, textbook-verified "
        "causal, regulatory, or dependency relationship with the right arrow direction; never invent fake links "
        "between unrelated concepts or parallel effects.\n"
        "5. Prefer dynamic mechanism verbs (e.g. 'regulates', 'depends on', 'needed to see', "
        "'jointly determines') and include a one-sentence rationale.\n\n"
        "Output ONLY valid JSON:\n"
        "{\n"
        '  "cross_links": [\n'
        "    {\n"
        '      "from_concept": "c12",\n'
        '      "linking_phrase": "needed to see",\n'
        '      "to_concept": "c13",\n'
        '      "proposition_type": "dynamic",\n'
        '      "rationale": "Shows why creativity bridges cognitive structure and cross-links."\n'
        "    }\n"
        "  ]\n"
        "}"
    )


def build_semantic_fact_audit_prompt(graph_ir: NovakGraphIR) -> str:
    """Build lightweight Stage 5a diff-only prompt for factual, causal, example, and grade review."""
    concepts_lines = "\n".join(
        f"- {c.id}: '{c.label}' [L{c.level}, {c.branch_group}, {c.node_type}]" for c in graph_ir.concepts
    )
    sentences = format_propositions_as_sentences(graph_ir.concepts, graph_ir.propositions)

    if is_zh_language(graph_ir.language):
        grade_label = _GRADE_LABEL_ZH.get(graph_ir.target_grade, "通用")
        must_line = (
            f"必含核心概念：{', '.join(graph_ir.must_include_concepts)}\n" if graph_ir.must_include_concepts else ""
        )
        grade_check_rule = ""
        if graph_ir.target_grade in ("primary", "middle", "high"):
            grade_check_rule = (
                f"5. 【{grade_label}学段超纲/黑话核查】：如果出现明显超出{grade_label}课标难度的大学/研究生专业术语"
                "（如小学出现源库关系/维管运输/机械利益/黄白交角/沙罗周期/冗余路径，初中出现薄透镜近似/通气血流匹配/碳酸氢盐运输/制宪权/规范互构性）"
                f"或晦涩学术套壳词，用 rename_concept 替换为贴合{grade_label}教材的平实规范词（2-12字，不与现有概念重名）。\n"
            )
        return (
            "你是一位极其严谨的学科教研审校专家，现在执行【轻量级命题事实与因果微审】。\n"
            "你只负责输出【极简增量补丁（patches）】修复明确的教学硬伤，绝不要重写整张图，也不要做无关的措辞润色！\n\n"
            f"焦点问题：{graph_ir.focus_question}\n"
            f"学科：{graph_ir.domain or '通用'} | 目标学段：{grade_label}\n"
            f"{must_line}\n"
            f"概念列表：\n{concepts_lines}\n\n"
            f"命题清单（按编号 1..N 逐句顺读检查）：\n{sentences}\n\n"
            "请严格只检查以下教学红线：\n"
            "1. 【180° 因果方向倒置】：逐句顺读「[from] + (linking_phrase) + [to]」，如果把“结果→原因”误写成了主动施动词"
            "（如“气压带移动 —驱动→ 太阳直射点移动”“阶梯地势阻挡 —驱动→ 青藏高原隆起”）：\n"
            "   - 对骨干竖向边（vertical），请优先用 `rephrase_edge` 将连接词改为溯因词（如“受控于”“取决于”“源于”），以保持层级不倒置；\n"
            "   - 对跨链（CROSS-LINK）或同层边，可用 `flip_edge` 对调方向（可同时给新连接词）。\n"
            "2. 【学科事实/定则/逻辑硬错】：检查是否存在课标事实错误（如食物链不应包含分解者、"
            "催化剂不改变化学平衡常数K、右手定则与安培定则混淆、原子种类/数目作用写反、"
            "地球自转效应错归为自转公转耦合、三圈环流形成气压带风带而非气压带驱动三圈环流、"
            "地中海气候不受季风环流调节、ATP循环不再生CO₂与O₂、或把正面推动因素与负面阻碍因素错绑在同一连接词如“受制于”下），"
            "用 `rephrase_edge`（若某概念挂错了上位父类，可在 `rephrase_edge` 中同时提供 `new_from_concept` "
            "改挂到正确的更上层概念！）或 `rename_concept` 精准纠正。\n"
            "3. 【幻觉交叉连接】：若某条 CROSS-LINK 在教科书中并无真实因果/制约关系（纯粹硬凑，如“四季更替→反馈影响→五带划分”"
            "“季风环流→调节→地中海气候”“复合宾语被动转换→制约→that引导宾语从句”），"
            "用 `delete_edge` 删除该跨链（注意：`delete_edge` 仅限 CROSS-LINK，严禁删除骨干边！）。\n"
            "4. 【假实例占位符或错乱“例如”】：\n"
            "   - 若某概念是“XX实例/示例/案例/示意图/对比图/总反应式”等占位符，或英文例句与所属语法功能不匹配"
            "（如拿被动语态谓语充当分词作定语例子），用 `rename_concept` 改为真实且精准的短例（英文不超过 6 词、末尾不加句号）；\n"
            "   - 若某条“例如”边连接的并不是「类别→具体个体」（例如把时序后继“传粉受精→例如→种子萌发”或方法“一词多义→例如→语境定词义”错标为“例如”），"
            "用 `rephrase_edge` 改为准确动词（如“发育形成”“借助”），必要时同步用 `rename_concept` 将 `new_node_type` 改为 'concept'。\n"
            f"{grade_check_rule}\n"
            "【重要约束】：\n"
            '- 如果逐条核查后【未发现以上实质性错误】，必须直接输出 `{"passed": true, '
            '"audit_summary": "未发现学科事实、因果倒置或学段硬伤", "patches": []}`，严禁没事找事！\n'
            "- 仅允许使用以下 4 种 op：`rephrase_edge`、`flip_edge`、`delete_edge`、`rename_concept`。\n"
            "- `edge_index` 为上方命题清单中的 1-based 序号，同时附上 `from_concept` 和 `to_concept` 便于精准定位；"
            "`new_label` 不可与图中已有概念重名，也不可含句号问号。\n\n"
            "严格只输出合法 JSON：\n"
            "{\n"
            '  "passed": true,\n'
            '  "audit_summary": "一句话总结",\n'
            '  "patches": [\n'
            "    {\n"
            '      "op": "rephrase_edge",\n'
            '      "edge_index": 3,\n'
            '      "from_concept": "c4",\n'
            '      "to_concept": "c8",\n'
            '      "new_linking_phrase": "受控于",\n'
            '      "proposition_type": "dynamic",\n'
            '      "reason": "修正因果倒置"\n'
            "    }\n"
            "  ]\n"
            "}"
        )

    grade_label_en = _GRADE_LABEL_EN.get(graph_ir.target_grade, "General")
    return (
        "You are a rigorous subject-matter reviewer executing [Lightweight Fact & Causal Audit].\n"
        "Output ONLY minimal diff patches for concrete factual, causal, example, or grade-level defects; "
        "do NOT rewrite the whole map or make cosmetic tweaks.\n\n"
        f"Focus question: {graph_ir.focus_question}\n"
        f"Domain: {graph_ir.domain or 'General'} | Target Grade: {grade_label_en}\n\n"
        f"Concepts:\n{concepts_lines}\n\n"
        f"Propositions (1-indexed):\n{sentences}\n\n"
        "Check ONLY these red-line defects:\n"
        "1. Inverted causal direction (effect -> drives -> cause): for vertical backbone edges, "
        "use `rephrase_edge` to an attribution predicate ('depends on', 'is driven by'); "
        "for CROSS-LINK / same-level edges, use `flip_edge`.\n"
        "2. Clear subject-matter factual errors or mixed opposite polarities under one shared verb: "
        "fix via `rephrase_edge` or `rename_concept`.\n"
        "3. Hallucinated CROSS-LINK with no real domain basis: remove via `delete_edge` (CROSS-LINK only).\n"
        "4. Placeholder examples ('Typical Example') or misclassified 'e.g.' links pointing to processes/methods: "
        "fix via `rename_concept` or `rephrase_edge`.\n"
        "5. Severe grade-level jargon mismatch for K-12 maps: simplify via `rename_concept`.\n\n"
        'If NO concrete defect is found, return `{"passed": true, '
        '"audit_summary": "No factual or causal defects found", "patches": []}`.\n'
        "Allowed ops: `rephrase_edge`, `flip_edge`, `delete_edge`, `rename_concept`.\n\n"
        "Output ONLY valid JSON:\n"
        "{\n"
        '  "passed": true,\n'
        '  "audit_summary": "One sentence summary",\n'
        '  "patches": []\n'
        "}"
    )


def build_critic_refine_prompt(
    graph_ir: NovakGraphIR,
    report: NovakValidationReport,
) -> str:
    """Build Stage 5 prompt for targeted symbolic repair + semantic/factual/grade review."""
    sentences = format_propositions_as_sentences(graph_ir.concepts, graph_ir.propositions)
    diagnostics = report.format_feedback_for_llm()
    current_json = json.dumps(
        {
            "branch_order": graph_ir.branch_order,
            "concepts": [
                {
                    "id": c.id,
                    "label": c.label,
                    "level": c.level,
                    "branch_group": c.branch_group,
                    "node_type": c.node_type,
                }
                for c in graph_ir.concepts
            ],
            "propositions": [
                {
                    "from_concept": p.from_concept,
                    "linking_phrase": p.linking_phrase,
                    "to_concept": p.to_concept,
                    "proposition_type": p.proposition_type,
                    "is_cross_link": p.is_cross_link,
                    "layout_hint": p.layout_hint,
                }
                for p in graph_ir.propositions
            ],
            "parking_lot": graph_ir.parking_lot,
        },
        ensure_ascii=False,
        indent=2,
    )

    if is_zh_language(graph_ir.language):
        grade_label = _GRADE_LABEL_ZH.get(graph_ir.target_grade, "通用")
        must_line = (
            f"必含核心概念原词：{', '.join(graph_ir.must_include_concepts)}\n" if graph_ir.must_include_concepts else ""
        )
        return (
            "你是诺瓦克概念图质量审查与学科教研修复专家，现在执行【第 5 阶段：定向质检与事实联合修复】。\n\n"
            f"焦点问题：{graph_ir.focus_question}\n"
            f"学科领域：{graph_ir.domain or '通用'} | 目标学段：{grade_label}\n"
            f"{must_line}"
            f"当前拓扑分类：{report.metrics.topology_class} | 概念数：{report.metrics.concept_count} | "
            f"层级深度：{report.metrics.hierarchy_depth} | 交叉连接：{report.metrics.cross_link_count} | "
            f"动态命题占比：{report.metrics.dynamic_proposition_ratio:.0%}\n\n"
            f"程序质检发现的问题清单：\n{diagnostics}\n\n"
            f"当前所有命题自然语言读法：\n{sentences}\n\n"
            f"当前图 JSON：\n{current_json}\n\n"
            "请一次完成以下【结构 + 事实 + 教学适配】联合精准修复：\n"
            "1. 彻底解决上述清单中的全部 ERROR，并尽可能消除 WARNING（确保全部节点从 c1 有向可达、每个 L1 分支向下展开、"
            "单层不超过 7 个概念、消除主干环路、修正 BACKBONE_LEVEL_REVERSAL 时务必把同层边设为 "
            "layout_hint='horizontal_chain' 或把目标节点的 level 改为源节点 level+1、"
            "严禁把大量主干边改成 is_cross_link=true 凑数——总交叉连接严格控制在 2-4 条、"
            "替换禁用/过长连接词、缩短超长概念、保持网状 Net 拓扑）。\n"
            "2. 【实例与核心词硬修】：彻底替换任何「XX实例/示例/案例/典型例句」假实例为真实具体事例（确保全图有 1-3 个真实例）；"
            "把漏掉的必含核心概念原词明确补回正图；若属中小学学段，将超纲大学黑话或抽象套壳词改为贴合该学段教材的平实词。\n"
            "3. 【事实与因果方向逐条终审】：逐句顺读上方自然语言命题，彻底修正任何 180° 因果倒置（上果下因改用“取决于/受控于/源于”）、"
            "学科事实硬错（定则混淆、催化剂改平衡常数、正反因素混绑同一动词等）、幻觉跨链以及错乱的“例如”归类。\n"
            "4. 保持已经正确的概念 id 和结构尽量稳定，不要无故推翻重做；确保唯一 Level 0 根概念且所有概念 2-12 字名词短语、无句号/问号/感叹号。\n\n"
            "只输出修复后的完整合法 JSON：\n"
            "{\n"
            '  "branch_order": [...],\n'
            '  "concepts": [...],\n'
            '  "propositions": [...],\n'
            '  "parking_lot": [...],\n'
            '  "repair_summary": "一句话说明修复了什么"\n'
            "}"
        )

    grade_label_en = _GRADE_LABEL_EN.get(graph_ir.target_grade, "General")
    must_line_en = (
        f"Must-include core concepts: {', '.join(graph_ir.must_include_concepts)}\n"
        if graph_ir.must_include_concepts
        else ""
    )
    return (
        "You are a Novak concept map quality auditor and subject-matter repair specialist.\n"
        "Execute [Stage 5: Targeted Structural + Factual Repair].\n\n"
        f"Focus question: {graph_ir.focus_question}\n"
        f"Domain: {graph_ir.domain or 'General'} | Target Grade: {grade_label_en}\n"
        f"{must_line_en}"
        f"Metrics: topology={report.metrics.topology_class}, concepts={report.metrics.concept_count}, "
        f"depth={report.metrics.hierarchy_depth}, cross_links={report.metrics.cross_link_count}, "
        f"dynamic_ratio={report.metrics.dynamic_proposition_ratio:.0%}\n\n"
        f"Deterministic validator diagnostics:\n{diagnostics}\n\n"
        f"Current propositions as sentences:\n{sentences}\n\n"
        f"Current graph JSON:\n{current_json}\n\n"
        "Repair instructions:\n"
        "1. Fix EVERY ERROR above and resolve WARNINGS where possible (connect orphans, break backbone cycles, "
        "fix level reversals or mark genuine feedback links is_cross_link=true, replace banned/long linking phrases, "
        "shorten verbose concepts, ensure >= 2 cross-branch links and Net topology).\n"
        "2. Replace any meta-placeholder examples with real concrete subject examples (1-3 examples total), restore "
        "missing must-include concepts, and replace out-of-grade jargon with age-appropriate textbook terms.\n"
        "3. Audit every sentence above for subject-matter factual accuracy, inverted causal arrows, hallucinated "
        "cross-links, and misclassified 'e.g.' edges.\n"
        "4. Preserve already-valid concepts and ids instead of rewriting from scratch.\n"
        "5. Maintain exactly one Level-0 root concept and concise noun labels without sentence punctuation.\n\n"
        "Output ONLY the repaired complete valid JSON:\n"
        "{\n"
        '  "branch_order": [...],\n'
        '  "concepts": [...],\n'
        '  "propositions": [...],\n'
        '  "parking_lot": [...],\n'
        '  "repair_summary": "One sentence summarizing what was fixed."\n'
        "}"
    )
