"""Starter bank for the teacher track: thinking maps, then the product.

Each family is one idea in three wordings. A draw takes one wording per family,
so two teachers do not share a stem just because they share the idea.
"""

from __future__ import annotations

from typing import Any

from services.features.certification.draw import SlotSpec

SEED_EXAM_ID = "6f2a1c90-ce01-4000-8000-00000000ce01"
LESSON_SLOT = SlotSpec("lesson", 50)
LEGACY_EXAM_TITLE = {
    "zh": "思维教学与平台认证",
    "en": "Thinking-map and platform certificate",
}
LESSON_EXAM_TITLE = {
    "zh": "创新教学设计与思维发展",
    "en": "Innovative Instructional Design and Thinking Development",
}

_MAPS: dict[str, tuple[str, str]] = {
    "double": ("双气泡图", "Double bubble map"),
    "bubble": ("气泡图", "Bubble map"),
    "circle": ("圆圈图", "Circle map"),
    "tree": ("树形图", "Tree map"),
    "brace": ("括号图", "Brace map"),
    "flow": ("流程图", "Flow map"),
    "multi": ("复流程图", "Multi-flow map"),
    "bridge": ("桥形图", "Bridge map"),
}


def _choice(key: str) -> tuple[str, str, str]:
    zh_text, en_text = _MAPS[key]
    return key, zh_text, en_text


def _question(
    number: int,
    topic: str,
    family: str,
    stem_zh: str,
    stem_en: str,
    correct: str,
    choices: list[tuple[str, str, str]],
) -> dict[str, Any]:
    return {
        "id": f"6f2a1c90-ce01-4000-8000-{number:012d}",
        "topic": topic,
        "family_key": family,
        "stem": {"zh": stem_zh, "en": stem_en},
        "correct_choice_id": correct,
        "choices": [{"id": cid, "zh": zh_text, "en": en_text} for cid, zh_text, en_text in choices],
    }


def seed_questions() -> list[dict[str, Any]]:
    """Twelve theory items and nine platform items. Enough for a 3+2 draw."""
    compare = [_choice("double"), _choice("bubble"), _choice("circle"), _choice("bridge")]
    classify = [_choice("tree"), _choice("brace"), _choice("flow"), _choice("multi")]
    sequence = [_choice("flow"), _choice("multi"), _choice("bridge"), _choice("brace")]
    cause = [_choice("multi"), _choice("flow"), _choice("tree"), _choice("circle")]
    canvas = [
        ("canvas", "MindGraph 画布", "MindGraph canvas"),
        ("library", "图书馆", "Library"),
        ("voice", "语音笔记", "Voice notes"),
        ("verify", "证书核验页", "Certificate check page"),
    ]
    follow = [
        ("pull", "被带到当前课件页", "They are taken to the current slide"),
        ("stay", "停在当前页，不会被拉走", "They stay on the current page"),
        ("cert", "自动获得一张证书", "They automatically receive a certificate"),
        ("homework", "替学生交上一份作业", "A student assignment is submitted for them"),
    ]
    space = [
        ("homework", "一份图示作业", "A diagram assignment"),
        ("cert", "一张可公开核验的证书", "A publicly checkable certificate"),
        ("attend", "校本培训的出席记录", "A training attendance mark"),
        ("paper", "题库抽出的试卷", "A paper drawn from the question bank"),
    ]
    return [
        _question(
            1,
            "theory",
            "compare",
            "要比较「猫」和「狗」的相同与不同，课上该用哪一种图？",
            "A class is comparing how cats and dogs are alike and different. Which map fits?",
            "double",
            compare,
        ),
        _question(
            2,
            "theory",
            "compare",
            "两个城市的气候要放在同一张图里看相同和不同，用哪一种？",
            "Two cities' climates belong on one map of similarities and differences. Which map?",
            "double",
            compare,
        ),
        _question(
            3,
            "theory",
            "compare",
            "学生说「这两首诗哪里像、哪里不像」，教师应打开哪一种图？",
            "Students ask where two poems are alike and where they differ. Which map?",
            "double",
            compare,
        ),
        _question(
            4,
            "theory",
            "classify",
            "把动物分成哺乳类、鸟类，再往下举例，用哪一种图？",
            "Sort animals into mammals and birds, then give examples. Which map?",
            "tree",
            classify,
        ),
        _question(
            5,
            "theory",
            "classify",
            "给「交通工具」分层归类，用哪一种图？",
            "Classify modes of transport into groups and subgroups. Which map?",
            "tree",
            classify,
        ),
        _question(
            6,
            "theory",
            "classify",
            "一门课要按单元、课题往下分，用哪一种图？",
            "A course splits into units and then topics. Which map?",
            "tree",
            classify,
        ),
        _question(
            7,
            "theory",
            "sequence",
            "把「洗手」的步骤按先后排出来，用哪一种图？",
            "Put the steps of washing hands in order. Which map?",
            "flow",
            sequence,
        ),
        _question(
            8,
            "theory",
            "sequence",
            "实验的操作要按先后写清楚，用哪一种图？",
            "An experiment's actions must stay in order. Which map?",
            "flow",
            sequence,
        ),
        _question(
            9,
            "theory",
            "sequence",
            "一个故事要按时间先后展开，用哪一种图？",
            "A story needs to unfold in time order. Which map?",
            "flow",
            sequence,
        ),
        _question(
            10,
            "theory",
            "cause",
            "要同时看见「下雨」的原因和结果，用哪一种图？",
            "Show both the causes and the effects of rain on one map. Which map?",
            "multi",
            cause,
        ),
        _question(
            11,
            "theory",
            "cause",
            "「迟到」会带来什么、又是因为什么，用哪一种图？",
            "Show why someone was late and what followed. Which map?",
            "multi",
            cause,
        ),
        _question(
            12,
            "theory",
            "cause",
            "一件事的前因和后果要写在同一张图的左右，用哪一种图？",
            "Causes on one side, effects on the other. Which map?",
            "multi",
            cause,
        ),
        _question(
            13,
            "platform",
            "canvas",
            "教师要当场生成一张思维导图，应打开哪里？",
            "A teacher needs to generate a mind map in class. Where do they open it?",
            "canvas",
            canvas,
        ),
        _question(
            14,
            "platform",
            "canvas",
            "改一个节点上的文字，是在哪里完成的？",
            "Editing the text on a node happens where?",
            "canvas",
            canvas,
        ),
        _question(
            15,
            "platform",
            "canvas",
            "从主题生成一张新图，入口在哪里？",
            "Where do you start a new diagram from a topic?",
            "canvas",
            canvas,
        ),
        _question(
            16,
            "platform",
            "follow",
            "校本培训里，讲师点「拉取」之后，在线教师会怎样？",
            "During school training, what happens after the instructor pulls the room?",
            "pull",
            follow,
        ),
        _question(
            17,
            "platform",
            "follow",
            "讲师点「停止」结束培训后，教师会怎样？",
            "After the instructor stops the training session, what happens to teachers?",
            "stay",
            follow,
        ),
        _question(
            18,
            "platform",
            "follow",
            "培训进行时，每位教师生成的图是怎样的？",
            "While training is live, whose diagram does each teacher generate?",
            "own",
            [
                ("own", "各人在自己的画布上生成", "Each teacher generates on their own canvas"),
                ("shared", "所有人改同一张图", "Everyone edits one shared diagram"),
                ("cert", "生成一张证书", "A certificate is generated"),
                ("homework", "直接变成学生作业", "It becomes a student assignment"),
            ],
        ),
        _question(
            19,
            "platform",
            "space",
            "学习空间里，学生交上来的是什么？",
            "In Learning Space, what does a student hand in?",
            "homework",
            space,
        ),
        _question(
            20,
            "platform",
            "space",
            "教师在学习空间里批改的是什么？",
            "What does a teacher review in Learning Space?",
            "homework",
            space,
        ),
        _question(
            21,
            "platform",
            "space",
            "班级学生登录后，侧栏主要保留哪一项工作？",
            "After a class student signs in, which work stays on the sidebar?",
            "homework",
            [
                ("homework", "图示作业", "Diagram assignments"),
                ("cert", "教师认证考试", "The teacher certification exam"),
                ("follow", "主持校本培训", "Hosting school training"),
                ("bank", "维护认证题库", "Editing the certification bank"),
            ],
        ),
    ]


def seed_exam() -> dict[str, Any]:
    """Initial settings for the shared lesson exam. Existing exam IDs stay valid."""
    return {
        "id": SEED_EXAM_ID,
        "title": LESSON_EXAM_TITLE,
        "pass_percent": 80,
        "time_limit_seconds": 1200,
        "slots": [{"topic": LESSON_SLOT.topic, "count": LESSON_SLOT.count}],
    }
