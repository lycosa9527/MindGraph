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

FACE_CHAT_TEMPLATE_IDS = ("graphic", "collab")
FACE_CHAT_DRAFT_IDS = (*FACE_CHAT_TEMPLATE_IDS, "timeline")
FACE_CHAT_TEMPLATE_ENDPOINT = "/api/mindmate/seminar/{session_id}/face-chat-template"
FACE_CHAT_TEMPLATE_REQUEST_TYPE = "mindmate"
_TRANSCRIPT_LIMIT = 48_000
_MAX_TOKENS = 6144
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


def _graphic(chinese: bool) -> str:
    """图文模板: decisions first, then topic cards."""
    if chinese:
        return "\n".join(
            [
                "你在整理一场已经结束的面谈，写成「图文模板」。只依据逐字稿，只输出 JSON，不要 Markdown。",
                "读者要先看见这场谈话定下了什么，再按话题翻后面的卡片。",
                "title：不超过 18 个字，用谈话里的事命名。不要写成「会议纪要」或「图文模板」。",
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


def _collab(chinese: bool) -> str:
    """协同知识建构: a teaching-research review of how the group built understanding."""
    if chinese:
        return "\n".join(
            [
                "你在以协同知识建构视角，对这份学科集体教研转写内容做总结，面向教研组复盘。只依据逐字稿，只输出 JSON，不要 Markdown。",
                "不编造观点。无法确认的应答关系不强行绑定。如果研讨缺少互动辨析，如实说明。",
                "title：教研主题，不超过 18 个字。不要写成「会议纪要」或「协同知识建构」。",
                "summary：两到三句。这次要解决什么，以及讨论后有没有形成可复盘的结果。没有定论就写明还没定。",
                "sections 八个键都要在，没有依据就给空数组：",
                "basics：基础信息。写教研主题、研讨类型。类型只根据谈话判断，例如集体备课、课例研讨、专题研修。判断不了就写「研讨类型未能从转写确认」。",
                "start：研讨起点。本次要解决的核心问题，以及大家最初提出的设想。",
                "links：观点联结与经验补充。教师之间互相延伸、分享教学经验与依据。写清是谁接了谁的话；接不上就只写各自补充了什么，不要硬配成应答。",
                "debate：辨析与争议点。疑问、不同看法、教学两难、风险讨论。没有互动辨析时，写明本次缺少互动辨析。",
                "consensus：修正与共建共识。经过讨论后共同敲定或调整后的教学方案与理解。共识和个人保留看法分开写，条目前标明「共识：」或「保留：」。",
                "landing：落地安排。试教、分工、材料等。没人认领就不要写负责人，没说时间就不要写时间。",
                "open：后续待探究新问题。本次没有解决、留到后续继续研究的内容。",
                "thread：简短建构脉络小结。用两三条写问题如何被提出、补充、辨析，以及停在何处。不要复述上面各节的原句。",
                'JSON：{"title":"","summary":"","sections":{"basics":[],"start":[],"links":[],'
                '"debate":[],"consensus":[],"landing":[],"open":[],"thread":[]}}',
                _JSON_TAIL_ZH,
            ]
        )
    return "\n".join(
        [
            "Summarize this subject teaching-research transcript from a collaborative knowledge-building view, "
            "for the teaching group to review. Use only the transcript. Output JSON only, no Markdown.",
            "Do not invent views. Do not force a reply link you cannot confirm. "
            "If the discussion never examined ideas with each other, say so.",
            "title: the research topic, at most 12 words. Do not title it meeting notes.",
            "summary: two or three sentences. What they needed to solve, and whether the talk produced a result "
            "the group can review. If nothing was settled, say so.",
            "sections must include all eight keys. Use an empty array when the transcript has no evidence:",
            "basics: the research topic and the kind of discussion, such as joint lesson planning or a lesson study. "
            "If the type cannot be confirmed, say so.",
            "start: the core problem and the ideas people first proposed.",
            "links: how teachers extended each other and shared teaching experience or evidence. "
            "Name who built on whom only when that reply is clear. Otherwise record each addition on its own.",
            "debate: questions, different views, teaching dilemmas, and risks. "
            "If the talk never examined ideas together, say that the discussion lacked that exchange.",
            "consensus: the teaching plan or understanding they adjusted or agreed after discussion. "
            "Separate shared agreements from views someone still held, and mark each line as shared or reserved.",
            "landing: trial teaching, owners, and materials. Do not add an owner or a time that was not said.",
            "open: questions this session did not solve and left for later study.",
            "thread: a short trace of how the idea was raised, extended, examined, and where it stopped. "
            "Do not copy sentences already used above.",
            'JSON: {"title":"","summary":"","sections":{"basics":[],"start":[],"links":[],'
            '"debate":[],"consensus":[],"landing":[],"open":[],"thread":[]}}',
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


_PROMPTS = {
    "graphic": _graphic,
    "collab": _collab,
    "timeline": _timeline,
}


def build_face_chat_template_prompt(
    *,
    template: str,
    language: str,
    speakers: str,
    transcript: str,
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
