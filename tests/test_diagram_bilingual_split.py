"""Bilingual spec mirror checks. The primary object stays valid when the mirror is dropped."""

from agents.diagram_bilingual.bridge_mirror import bridge_has_inline_gloss, stamp_bridge_bilingual
from agents.diagram_bilingual.split import mirror_matches, peel_bilingual_spec, transplant_secondary
from utils.bilingual_prompt import bilingual_max_tokens, bilingual_prompt_scope


def test_mirror_matches_parallel_lists() -> None:
    """Parallel string lists count as the same shape."""
    primary = {"topic": "光合作用", "context": ["叶绿体", "阳光"]}
    secondary = {"topic": "Photosynthesis", "context": ["Chloroplast", "Sunlight"]}
    assert mirror_matches(primary, secondary) is True


def test_peel_drops_short_secondary_and_keeps_primary() -> None:
    """A short mirror is removed and the primary lists stay."""
    spec = {
        "topic": "光合作用",
        "context": ["叶绿体", "阳光"],
        "secondary": {"topic": "Photosynthesis", "context": ["Chloroplast"]},
    }
    assert peel_bilingual_spec(spec, "zh", "en") is False
    assert "secondary" not in spec
    assert spec["context"] == ["叶绿体", "阳光"]


def test_peel_keeps_matching_mirror_and_records_languages() -> None:
    """A matching mirror stays and records the language pair."""
    spec = {
        "topic": "光合作用",
        "children": [{"text": "光", "children": []}],
        "secondary": {
            "topic": "Photosynthesis",
            "children": [{"text": "Light", "children": []}],
        },
    }
    assert peel_bilingual_spec(spec, "zh", "en") is True
    assert spec["languages"] == {"primary": "zh", "secondary": "en"}
    assert spec["secondary"]["children"][0]["text"] == "Light"


def test_transplant_trims_extra_items_and_copies_agent_ids() -> None:
    """Extra mirror items are trimmed and agent ids are copied onto it."""
    raw = {
        "topic": "光合作用",
        "children": [{"text": "光"}],
        "secondary": {
            "topic": "Photosynthesis",
            "children": [{"text": "Light"}, {"text": "Water"}],
        },
    }
    built = {
        "topic": "光合作用",
        "children": [{"id": "light", "text": "光"}],
    }
    transplant_secondary(raw, built)
    assert built["secondary"]["topic"] == "Photosynthesis"
    assert built["secondary"]["children"] == [{"id": "light", "text": "Light"}]
    assert mirror_matches(built, built["secondary"]) is True


def test_concept_map_canvas_keeps_secondary_mirror() -> None:
    """A Novak canvas persist spec keeps a matching second-language node list."""
    spec = {
        "type": "concept_map",
        "topic": "焦点问题：光合作用发生在哪里？",
        "nodes": [
            {"id": "focus-question", "text": "焦点问题：光合作用发生在哪里？", "type": "topic"},
            {"id": "c1", "text": "叶绿体", "type": "branch"},
        ],
        "connections": [],
        "secondary": {
            "type": "concept_map",
            "topic": "Focus question: Where does photosynthesis occur?",
            "nodes": [
                {
                    "id": "focus-question",
                    "text": "Focus question: Where does photosynthesis occur?",
                    "type": "topic",
                },
                {"id": "c1", "text": "Chloroplast", "type": "branch"},
            ],
            "connections": [],
        },
    }
    assert peel_bilingual_spec(spec, "zh", "en") is True
    assert spec["secondary"]["nodes"][1]["text"] == "Chloroplast"


def test_bridge_rebuild_keeps_a_complete_second_language() -> None:
    """Existing pair glosses plus the model's new pairs stay one mirror."""
    spec = {
        "relating_factor": "as",
        "dimension": "首都到国家",
        "analogies": [
            {"left": "北京", "right": "中国"},
            {"left": "东京", "right": "日本"},
        ],
        "alternative_dimensions": ["货币到国家"],
    }
    stamp_bridge_bilingual(
        spec,
        {
            "secondary": {
                "dimension": "Capital to country",
                "analogies": [{"left": "Tokyo", "right": "Japan"}],
                "alternative_dimensions": ["Currency to country"],
            }
        },
        [{"left": "北京", "right": "中国", "left_secondary": "Beijing", "right_secondary": "China"}],
    )
    assert "left_secondary" not in spec["analogies"][0]
    assert peel_bilingual_spec(spec, "zh", "en") is True
    mirror = spec["secondary"]["analogies"]
    assert mirror[0] == {"left": "Beijing", "right": "China"}
    assert mirror[1] == {"left": "Tokyo", "right": "Japan"}


def test_bridge_rebuild_keeps_partial_glosses_inline() -> None:
    """One missing line stays off the mirror and does not erase the lines we have."""
    spec = {
        "relating_factor": "as",
        "dimension": "首都到国家",
        "analogies": [
            {"left": "北京", "right": "中国"},
            {"left": "东京", "right": "日本"},
        ],
        "alternative_dimensions": ["货币到国家"],
    }
    stamp_bridge_bilingual(
        spec,
        {"secondary": {"analogies": [{"left": "Tokyo", "right": "Japan"}]}},
        [{"left": "北京", "right": "中国", "left_secondary": "Beijing", "dimension_secondary": "Capital"}],
    )
    assert "secondary" not in spec
    assert bridge_has_inline_gloss(spec) is True
    assert spec["analogies"][0]["left_secondary"] == "Beijing"
    assert spec["analogies"][1] == {
        "left": "东京",
        "right": "日本",
        "left_secondary": "Tokyo",
        "right_secondary": "Japan",
    }
    assert spec["dimension_secondary"] == "Capital"


def test_bilingual_max_tokens_stays_put_for_a_single_language() -> None:
    """A single-language call keeps its token cap. A bilingual call raises it."""
    assert bilingual_max_tokens(1000) == 1000
    with bilingual_prompt_scope("en"):
        assert bilingual_max_tokens(1000) == 8192
        assert bilingual_max_tokens(4000) == 8192
