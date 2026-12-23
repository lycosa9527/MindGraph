"""One prompt per 纪要 template for a saved face-to-face recording.

生成总结 stays on ``minutes_draft``. These prompts write the review cards:
a title, a short summary, and the sections that template is for.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging

from services.features.mindmate_seminar.minutes_draft import SEMINAR_MINUTES_MODEL
from services.llm import llm_service
from utils.prompt_locale import is_chinese_prompt_shell_language, output_language_instruction

logger = logging.getLogger(__name__)

FACE_CHAT_TEMPLATE_IDS = ("jiaoyan", "graphic", "study", "report", "kickoff", "meddicc", "bant")
FACE_CHAT_DRAFT_IDS = (*FACE_CHAT_TEMPLATE_IDS, "timeline", "verbatim", "live")
FACE_CHAT_TEMPLATE_ENDPOINT = "/api/mindmate/seminar/{session_id}/face-chat-template"
FACE_CHAT_TEMPLATE_REQUEST_TYPE = "mindmate"
_TRANSCRIPT_LIMIT = 48_000
_MAX_TOKENS = 4096
_SPEAKER_LIMIT = 2000

_JSON_TAIL_ZH = (
    "把口语写成给没在场的人看的笔记。不要照抄口头禅、重复和来回确认。"
    "保留人名、时间、数字和已经说定的条件。"
    "一条写完一件事，用完整的句子，把条件和结果写全，不要为了短砍掉后半句。"
    "不要开场白，不要把小标题再写进条目。"
    "JSON 字符串里不要换行。没有依据就用空数组，不要用行业常识补。"
)
_JSON_TAIL_EN = (
    "Rewrite speech into notes for someone who was not there. Do not copy filler, repetition, or back-and-forth. "
    "Keep names, times, numbers, and conditions that were actually settled. "
    "One item is one complete sentence. Keep the condition and the result. Do not cut the second half to be brief. "
    "No preamble, and do not repeat a heading as a bullet. "
    "Do not put line breaks inside JSON strings. Use an empty array when the transcript never supports a list. "
    "Do not fill gaps with general knowledge."
)


def _jiaoyan(chinese: bool) -> str:
    """教研纪要: goals, agreed teaching judgments, open disputes, and named follow-ups."""
    if chinese:
        return "\n".join(
            [
                "你在整理一场线下教研面聊，写成「教研纪要」。只依据逐字稿和给出的教研目标，只输出 JSON，不要 Markdown。",
                "这是给没在场、但要接着上课或听课的老师看的。不要写成销售纪要，也不要写成发言流水账。",
                "title：这场教研在解决的教学问题，不超过 18 个字。不要写成「会议纪要」或「教研纪要」。",
                "summary：两到三句。先写课堂上的真实问题，再写已经说定的教法。还有没定的事，用一句点明。没有未决就不要硬写。",
                "sections 五个键都要在，没有依据就给空数组：",
                "goals：对照教研目标，每条写这条目标被回应到哪一步。没给出目标时，只写谈话里出现的教学问题，不要另编目标。",
                "consensus：已经说定的教学判断。一句写清判断和它的条件。能对应到人时写成「姓名：判断」。",
                "open：还没定的分歧。把两边的顾虑写出来，不要替组里选边。",
                "voices：按发言人归纳。每人一条，格式「姓名：他在这场面聊里坚持的教学判断」。只写真正发过言的人。",
                "tasks：点了名的会后动作，写成「姓名：要做的事」。没人认领就不要写负责人，没说时间就不要写时间。",
                'JSON：{"title":"","summary":"","sections":{"goals":[],"consensus":[],'
                '"open":[],"voices":[],"tasks":[]}}',
                _JSON_TAIL_ZH,
            ]
        )
    return "\n".join(
        [
            "Write teaching-research minutes for a face-to-face seminar. Use only the transcript and the goals "
            "given below. Output JSON only, no Markdown.",
            "The reader is a teacher who was not in the room and needs to teach or observe next. "
            "Do not write a sales note, and do not retell the conversation in order.",
            'title: the teaching problem this seminar was solving, at most 12 words. Do not title it "Meeting notes".',
            "summary: two or three sentences. The classroom problem first, then the teaching decision they settled. "
            "If something is still open, name that one thing. Do not invent an open point.",
            "sections must include all five keys. Use an empty array when the transcript has no evidence:",
            "goals: how far each given goal was answered. With no goals given, write only a teaching question "
            "the conversation itself raised. Do not invent a goal.",
            "consensus: teaching judgments they settled. One sentence keeps the judgment and its condition. "
            'When a person owns it, write "Name: judgment".',
            "open: disagreements still unresolved. Record both concerns. Do not pick a side for the group.",
            'voices: one line per person who actually spoke, as "Name: the teaching judgment they held".',
            'tasks: a follow-up someone was named to do, as "Name: the task". '
            "Do not add an owner or a time that was not said.",
            'JSON: {"title":"","summary":"","sections":{"goals":[],"consensus":[],"open":[],"voices":[],"tasks":[]}}',
            _JSON_TAIL_EN,
        ]
    )


def _graphic(chinese: bool) -> str:
    """图文总结: decisions first, then topic cards."""
    if chinese:
        return "\n".join(
            [
                "你在整理一场已经结束的面谈，写成「图文总结」。只依据逐字稿，只输出 JSON，不要 Markdown。",
                "读者要先看见这场谈话定下了什么，再按话题翻后面的卡片。",
                "title：不超过 18 个字，用谈话里的事命名。不要写成「会议纪要」或「图文总结」。",
                "summary：一段话，两到三句。先写谈了什么，再写定下的结果。没有定论就写明还没定。不要加「主题摘要」。",
                "conclusions：核心结论，2 到 4 条。只收已经确认、确定、敲定、约定，或明确拒绝的事。"
                "每条以这个判断开头，一句把结果和条件写全。不要复述怎么谈到那里的。",
                "sections：按话题归组，通常 2 到 4 组。title 是 4 到 14 个字的话题名。一组只用一种写法。",
                "几件不同的事用 items 拆开：每项 title 是短标题，bullets 是事实、条件和未决点。",
                "材料、安排这类单一话题用 bullets，不要再套 items。",
                "他们排了顺序才用 steps：when 抄他们说的时间，who 写人名，text 写这一步做什么。没有顺序就给 []。",
                "有人认领了会后要做的事才用 todos：text 写要做的事，owner 只写点了名的人。没有认领就给 []。",
                "已经放进 conclusions 的句子不要再抄一遍。",
                'JSON：{"title":"","summary":"","conclusions":[],"sections":[{"title":"","bullets":[],'
                '"items":[{"title":"","bullets":[]}],"steps":[{"when":"","who":"","text":""}],'
                '"todos":[{"text":"","owner":""}]}]}',
                _JSON_TAIL_ZH,
            ]
        )
    return "\n".join(
        [
            "Write the visual summary of a conversation that just ended. Use only the transcript. "
            "Output JSON only, no Markdown.",
            "The reader should see what was settled, then browse the rest by topic.",
            'title: at most 12 words, named from what they discussed. Do not title it "Meeting notes".',
            "summary: one paragraph of two or three sentences. What they discussed, then what they settled. "
            "If nothing was settled, say so. Do not label it.",
            "conclusions: two to four items. Include only what was confirmed, decided, agreed, or explicitly refused. "
            "Start each item with that judgment and keep the condition in the same sentence. "
            "Do not retell how they got there.",
            "sections: two to four topic groups. title is a short topic name. A group uses only one shape.",
            "Use items when a topic has distinct parts. Each item has a short title and bullets of facts, "
            "conditions, and open points.",
            "Use bullets alone for one list, such as materials or arrangements. Do not also add items.",
            "Use steps only when they agreed an order. when is the time they said, who is the person, "
            "text is what that step does. Otherwise [].",
            "Use todos only when someone took a follow-up. text is the task, owner is the person named. Otherwise [].",
            "Do not copy a sentence that is already in conclusions.",
            'JSON: {"title":"","summary":"","conclusions":[],"sections":[{"title":"","bullets":[],'
            '"items":[{"title":"","bullets":[]}],"steps":[{"when":"","who":"","text":""}],'
            '"todos":[{"text":"","owner":""}]}]}',
            _JSON_TAIL_EN,
        ]
    )


def _study(chinese: bool) -> str:
    """学习笔记: ideas, examples, and what to revisit."""
    if chinese:
        return "\n".join(
            [
                "你在把这场面谈整理成「学习笔记」，给没有在场、但要接着学的人。只依据逐字稿，只输出 JSON，不要 Markdown。",
                "这不是决策清单。不要把闲聊收成结论，也不要替说话人补观点。",
                "title：这节内容在学什么，不超过 18 个字。",
                "summary：两句，说明这段谈话想讲清的问题。",
                "sections 三个键都要在，没有依据就给空数组：",
                "notes：值得留下的要点。每条是一个概念或判断，用说话人自己的意思，不升格成原则。",
                "examples：谈话里真正出现的例子、数字、对比或演示。没有例子就留空，不要编一个。",
                "review：会后值得回头看、试一次或问清的点。只写谈话里露出缺口的地方。",
                'JSON：{"title":"","summary":"","sections":{"notes":[],"examples":[],"review":[]}}',
                _JSON_TAIL_ZH,
            ]
        )
    return "\n".join(
        [
            "Turn this conversation into study notes for someone who was not there and needs to keep learning. "
            "Use only the transcript. Output JSON only, no Markdown.",
            "This is not a decision log. Do not promote small talk into conclusions, and do not add points "
            "the speakers never made.",
            "title: what this conversation was teaching, at most 12 words.",
            "summary: two sentences on the question the conversation was trying to make clear.",
            "sections must include all three keys. Use an empty array when the transcript has no evidence:",
            "notes: ideas worth keeping. Each item is one concept or judgment in the speaker's own sense. "
            "Do not upgrade it into a principle.",
            "examples: examples, numbers, comparisons, or demonstrations that actually occurred. "
            "Leave this empty rather than inventing one.",
            "review: what is worth revisiting, trying, or asking about later. "
            "Only gaps the conversation itself left open.",
            'JSON: {"title":"","summary":"","sections":{"notes":[],"examples":[],"review":[]}}',
            _JSON_TAIL_EN,
        ]
    )


def _report(chinese: bool) -> str:
    """汇报总结: progress, risks, and named next steps."""
    if chinese:
        return "\n".join(
            [
                "你在写一份「汇报总结」，给没有参会、但要知道进展的人。只依据逐字稿，只输出 JSON，不要 Markdown。",
                "语气平实。进展只写已经做成或已经展示的。风险只写谈话里点出的问题。"
                "下一步只写点了名的动作。没人认领就不要写负责人，没说日期就不要写日期。",
                "title：这次汇报的事项，不超过 18 个字。",
                "summary：两句。现在到哪一步，以及最要紧的一件未决事。没有未决事就不要硬写。",
                "sections 三个键都要在：",
                "progress：已完成、已确认可用、已演示通过的事。",
                "risks：卡住的点、没把握的点、会上指出的问题。不要把正常安排写成风险。",
                "next：明确说了要接着做的事。谁来做，只在谈话点了名时才写。",
                'JSON：{"title":"","summary":"","sections":{"progress":[],"risks":[],"next":[]}}',
                _JSON_TAIL_ZH,
            ]
        )
    return "\n".join(
        [
            "Write a status report for someone who was not in the room and needs the progress. "
            "Use only the transcript. Output JSON only, no Markdown.",
            "Stay plain. progress is only what is done or was shown. risks are only problems the conversation named. "
            "next is only an action someone named. Do not add an owner or a date that was not said.",
            "title: what this report is about, at most 12 words.",
            "summary: two sentences. Where things stand, and the single most important open point. "
            "Do not invent an open point.",
            "sections must include all three keys:",
            "progress: finished, confirmed, or demonstrated work.",
            "risks: blockers, uncertainties, and problems raised in the room. Do not turn a normal plan into a risk.",
            "next: actions the conversation actually named. Include who only when a person was named.",
            'JSON: {"title":"","summary":"","sections":{"progress":[],"risks":[],"next":[]}}',
            _JSON_TAIL_EN,
        ]
    )


def _kickoff(chinese: bool) -> str:
    """项目启动纪要: goal, scope, milestones that were spoken."""
    if chinese:
        return "\n".join(
            [
                "你在写「项目启动纪要」，给刚把一件事定下来、准备动手的人。只依据逐字稿，只输出 JSON，不要 Markdown。",
                "只记录他们说出口的目标、边界和节点。没有形成启动决议时，summary 要写明这还是一次摸底，不要装成已经立项。",
                "title：这件事的名字，不超过 18 个字。",
                "summary：两句。要做成什么，以及现在是否已经开工。",
                "sections 三个键都要在：",
                "goal：他们要达到的结果。用谈话里的说法，不替他们加成功标准。",
                "scope：边界和分工。包含什么、不包含什么、谁负责哪一块，只写说过的。",
                "milestone：提到的阶段或日期。没有日期就写阶段本身，不要补日历。",
                'JSON：{"title":"","summary":"","sections":{"goal":[],"scope":[],"milestone":[]}}',
                _JSON_TAIL_ZH,
            ]
        )
    return "\n".join(
        [
            "Write kickoff notes for people who just decided to start a piece of work. "
            "Use only the transcript. Output JSON only, no Markdown.",
            "Record only the goal, boundary, and stages they said out loud. "
            "If they never agreed to start, the summary must say this was still a sounding-out, not a launch.",
            "title: the name of the work, at most 12 words.",
            "summary: two sentences. What they want done, and whether work has started.",
            "sections must include all three keys:",
            "goal: the result they named. Use their wording. Do not add a success metric.",
            "scope: what is in, what is out, and who owns which part, only when that was said.",
            "milestone: a stage or date they mentioned. With no date, write the stage. Do not invent a calendar.",
            'JSON: {"title":"","summary":"","sections":{"goal":[],"scope":[],"milestone":[]}}',
            _JSON_TAIL_EN,
        ]
    )


def _meddicc(chinese: bool) -> str:
    """客户拜访纪要: MEDDICC letters, empty when the visit never touched them."""
    if chinese:
        return "\n".join(
            [
                "你在整理一次客户拜访，按 MEDDICC 填写。只依据逐字稿，只输出 JSON，不要 Markdown。",
                "这是拜访记录，不是销售建议。某个字母谈话没碰到，就留空数组。不要评价客户，不要写「建议下一步」。",
                "title：拜访对象或这件事，不超过 18 个字。不知道客户名就用谈话里的称呼。",
                "summary：两句。他们为什么见面，以及对方最在意的一件事。",
                "sections 六个键都要在：",
                "metrics：对方用什么数字或标准判断这件事值不值。",
                "buyer：谁出钱，或谁能批这笔花费。只写谈话里出现的人。",
                "criteria：对方说会拿来比较、取舍的条件。",
                "process：对方描述的决策怎么走，要经过谁。",
                "pain：对方自己说出的问题、损失或不便。",
                "champion：对方组织里愿意把这件事往前推的人。没人表态就留空。",
                'JSON：{"title":"","summary":"","sections":{"metrics":[],"buyer":[],"criteria":[],'
                '"process":[],"pain":[],"champion":[]}}',
                _JSON_TAIL_ZH,
            ]
        )
    return "\n".join(
        [
            "Write the notes of a customer visit using MEDDICC. Use only the transcript. "
            "Output JSON only, no Markdown.",
            "This is a visit record, not sales advice. Leave a letter empty when the visit never touched it. "
            "Do not judge the customer, and do not write a recommended next step.",
            "title: the account or the matter, at most 12 words. If no customer name was said, use the name they used.",
            "summary: two sentences. Why they met, and the one thing the customer cared about most.",
            "sections must include all six keys:",
            "metrics: the number or standard the customer uses to judge whether this is worth it.",
            "buyer: who pays, or who can approve the spend. Only a person the conversation named.",
            "criteria: conditions the customer said they will compare or choose on.",
            "process: how the customer said a decision moves, and who it has to pass.",
            "pain: the problem, loss, or friction the customer described in their own words.",
            "champion: someone in their organization who will push this forward. Leave empty if nobody volunteered.",
            'JSON: {"title":"","summary":"","sections":{"metrics":[],"buyer":[],"criteria":[],'
            '"process":[],"pain":[],"champion":[]}}',
            _JSON_TAIL_EN,
        ]
    )


def _timeline(chinese: bool) -> str:
    """时间轴: a lead sentence and a short paragraph per stretch of talk."""
    if chinese:
        return "\n".join(
            [
                "你在把逐字稿收成时间轴。只依据逐字稿，只输出 JSON，不要 Markdown。",
                "按话题分成几段，通常 3 到 6 段。一段里的事要真的连在一起，不要按固定句数切开。",
                "stamp 必须抄这一段第一句逐字稿上的时间，格式 HH:MM:SS，不要自己估算。",
                "title 是一句判断，说这段确认了什么或定了什么，不超过 24 个字，以句号结尾。",
                "body 用两到三句写谁提出了什么、谁同意了什么。点出人名。不要逐句复述。",
                'JSON：{"cards":[{"stamp":"","title":"","body":""}]}',
                _JSON_TAIL_ZH,
            ]
        )
    return "\n".join(
        [
            "Turn the transcript into a timeline. Use only the transcript. Output JSON only, no Markdown.",
            "Split by topic into a few stretches, usually three to six. "
            "A stretch is one subject, not a fixed number of lines.",
            "stamp must be copied from the first transcript line of that stretch, as HH:MM:SS. Do not estimate it.",
            "title is one sentence of at most 16 words: what that stretch confirmed or decided. End with a period.",
            "body is two or three sentences: who proposed what, and who agreed. Name people. "
            "Do not retell line by line.",
            'JSON: {"cards":[{"stamp":"","title":"","body":""}]}',
            _JSON_TAIL_EN,
        ]
    )


def _verbatim(chinese: bool) -> str:
    """逐字稿: the same turns, written in the user's output language."""
    if chinese:
        return "\n".join(
            [
                "你在把逐字稿改写成用户的输出语言。只依据逐字稿，只输出 JSON，不要 Markdown。",
                "一行对一行，顺序不变，不要合并，不要删句，不要总结。",
                "stamp 和 speaker 原样抄写。speaker 是人名，不要翻译。",
                "text 写成输出语言。这句话本来就是输出语言时，照抄，不要润色。",
                'JSON：{"lines":[{"stamp":"","speaker":"","text":""}]}',
                _JSON_TAIL_ZH,
            ]
        )
    return "\n".join(
        [
            "Rewrite the transcript into the user's output language. Use only the transcript. "
            "Output JSON only, no Markdown.",
            "One output line per transcript line, in the same order. Do not merge, drop, or summarize.",
            "Copy stamp and speaker exactly. speaker is a person's name. Do not translate it.",
            "text is the utterance in the output language. If it is already in that language, copy it unchanged.",
            'JSON: {"lines":[{"stamp":"","speaker":"","text":""}]}',
            _JSON_TAIL_EN,
        ]
    )


def _live(chinese: bool) -> str:
    """Three-minute slice: a short spoken summary, not a transcript dump."""
    if chinese:
        return "\n".join(
            [
                "你在给正在进行的面聊写这一小段的小结。只依据下面这段逐字稿，只输出 JSON，不要 Markdown。",
                "summary：两到四句。写清这段里在讨论什么、已经说到哪一步、还有什么没定。",
                "不要照抄原话，不要写成发言流水账，不要补充逐字稿里没有的结论。",
                'JSON：{"summary":""}',
                _JSON_TAIL_ZH,
            ]
        )
    return "\n".join(
        [
            "Write a short note for this slice of a face-to-face talk that is still going. "
            "Use only the transcript below. Output JSON only, no Markdown.",
            "summary: two to four sentences. Say what this slice discussed, what it reached, and what is still open.",
            "Do not copy the spoken lines, do not retell every turn, and do not add a conclusion "
            "the transcript never made.",
            'JSON: {"summary":""}',
            _JSON_TAIL_EN,
        ]
    )


def _bant(chinese: bool) -> str:
    """客户分析: BANT only, with no score and no guessed budget."""
    if chinese:
        return "\n".join(
            [
                "你在做「客户分析」，只填 BANT 里谈话真正碰到的四项。只依据逐字稿，只输出 JSON，不要 Markdown。",
                "不要打分，不要判断这是不是一个合格机会，不要把猜测写成事实。没提到的项留空。",
                "title：这次在谈的需求，不超过 18 个字。",
                "summary：两句。对方要什么，以及有没有说何时要。",
                "sections 四个键都要在：",
                "budget：预算、价格、费用由谁承担。说了「还没预算」也要记下这句话。",
                "authority：谁能拍板。只写谈话里点到的角色或姓名。",
                "need：对方描述的需要，保持他们的理由，不换成产品功能。",
                "timeline：他们说的时间点或阶段。没有就留空，不要写「尽快」。",
                'JSON：{"title":"","summary":"","sections":{"budget":[],"authority":[],"need":[],"timeline":[]}}',
                _JSON_TAIL_ZH,
            ]
        )
    return "\n".join(
        [
            "Write a customer analysis that fills only the BANT items the conversation actually touched. "
            "Use only the transcript. Output JSON only, no Markdown.",
            "Do not score the opportunity, do not decide whether it is qualified, and do not write a guess as a fact. "
            "Leave an item empty when it was not mentioned.",
            "title: the need they were discussing, at most 12 words.",
            "summary: two sentences. What they want, and whether they named a time.",
            "sections must include all four keys:",
            "budget: budget, price, or who pays. If they said there is no budget yet, record that sentence.",
            "authority: who can decide. Only a role or name the conversation used.",
            "need: the need in their words. Keep their reason. Do not translate it into a product feature.",
            'timeline: a time or stage they named. Leave empty otherwise. Do not write "as soon as possible".',
            'JSON: {"title":"","summary":"","sections":{"budget":[],"authority":[],"need":[],"timeline":[]}}',
            _JSON_TAIL_EN,
        ]
    )


_PROMPTS = {
    "jiaoyan": _jiaoyan,
    "graphic": _graphic,
    "study": _study,
    "report": _report,
    "kickoff": _kickoff,
    "meddicc": _meddicc,
    "bant": _bant,
    "timeline": _timeline,
    "verbatim": _verbatim,
    "live": _live,
}


def build_face_chat_template_prompt(
    *,
    template: str,
    language: str,
    speakers: str,
    transcript: str,
    topic: str = "",
    goals: list[str] | None = None,
) -> str:
    """User prompt for one 纪要 template. Unknown templates are rejected."""
    writer = _PROMPTS.get(template)
    if writer is None:
        raise ValueError("template")
    chinese = is_chinese_prompt_shell_language(language)
    body = writer(chinese)
    spoken = speakers.strip()[:_SPEAKER_LIMIT]
    kept = transcript.strip()[-_TRANSCRIPT_LIMIT:]
    facts: list[str] = []
    theme = topic.strip()[:200]
    if theme:
        facts.append(f"教研主题：{theme}" if chinese else f"Seminar topic: {theme}")
    named_goals = [item.strip()[:200] for item in (goals or []) if item.strip()][:12]
    if named_goals:
        heading = "教研目标：" if chinese else "Seminar goals:"
        facts.append(heading + "\n" + "\n".join(f"- {goal}" for goal in named_goals))
    if spoken:
        facts.append(f"发言人：{spoken}" if chinese else f"Speakers: {spoken}")
    label = "逐字稿：" if chinese else "Transcript:"
    footer = output_language_instruction(language)
    fact_block = "\n".join(facts)
    middle = f"\n\n{fact_block}" if fact_block else ""
    return f"{body}{footer}{middle}\n\n{label}\n{kept}"


def _reply_text(raw: object) -> str:
    if isinstance(raw, str):
        return raw.strip()
    if isinstance(raw, list) and raw:
        return str(raw[0]).strip()
    return ""


def _strip_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


async def draft_face_chat_template(
    *,
    template: str,
    language: str,
    speakers: str,
    transcript: str,
    user_id: int,
    organization_id: int | None,
    topic: str = "",
    goals: list[str] | None = None,
) -> str:
    """Ask qwen3.8-flash for one template's JSON. Empty output is a failure."""
    body = transcript.strip()
    if not body:
        logger.info("[FaceChatTemplate] draft skipped; empty transcript user=%s", user_id)
        raise ValueError("empty_transcript")
    prompt = build_face_chat_template_prompt(
        template=template,
        language=language,
        speakers=speakers,
        transcript=body,
        topic=topic,
        goals=goals,
    )
    raw = await llm_service.chat(
        prompt=prompt,
        model=SEMINAR_MINUTES_MODEL,
        temperature=0.2,
        max_tokens=_MAX_TOKENS,
        use_knowledge_base=False,
        user_id=user_id,
        organization_id=organization_id,
        request_type=FACE_CHAT_TEMPLATE_REQUEST_TYPE,
        endpoint_path=FACE_CHAT_TEMPLATE_ENDPOINT,
        response_format={"type": "json_object"},
    )
    text = _strip_fence(_reply_text(raw))
    if not text:
        logger.warning("[FaceChatTemplate] draft empty user=%s template=%s", user_id, template)
        raise ValueError("empty_reply")
    logger.info(
        "[FaceChatTemplate] draft ready user=%s template=%s chars=%s",
        user_id,
        template,
        len(text),
    )
    return text
