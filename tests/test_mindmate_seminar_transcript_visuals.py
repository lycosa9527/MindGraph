"""Seminar artifact scan covers the stored transcript, not only the live page."""

from services.features.mindmate_seminar.transcript_visuals import (
    diagrams_from_messages,
    documents_from_messages,
    merge_diagram_visuals,
)

_DIAGRAM_ID = "11111111-1111-4111-8111-111111111111"


def test_canvas_share_without_temp_image_stays_in_artifacts() -> None:
    """A library id is enough when the preview URL is not a temp PNG."""
    content = (
        "勾股定理的思维导图\n"
        f"![勾股定理的思维导图](/api/diagrams/{_DIAGRAM_ID}/preview)\n"
        f"<!-- mg-diagram-id:{_DIAGRAM_ID} -->"
    )
    found = diagrams_from_messages([(9, content)])
    assert found == [
        {
            "preview_id": _DIAGRAM_ID,
            "label": "勾股定理的思维导图",
            "message_id": 9,
            "image_path": f"/api/diagrams/{_DIAGRAM_ID}/preview",
            "diagram_id": _DIAGRAM_ID,
        }
    ]


def test_signed_temp_preview_keeps_the_query_and_skips_a_later_copy() -> None:
    """DingTalk and canvas PNGs stay listed once, signature included."""
    first = (
        "![勾股定理的思维导图](/api/temp_images/dingtalk_abcd1234_1.png?sig=abc&exp=9)\n"
        f"<!-- mg-diagram-id:{_DIAGRAM_ID} -->"
    )
    later = f"![again](/temp_images/diagram_{'ab' * 16}.png)\n<!-- mg-diagram-id:{_DIAGRAM_ID} -->"
    found = diagrams_from_messages([(3, first), (40, later)])
    assert len(found) == 1
    assert found[0]["preview_id"] == "abcd1234"
    assert found[0]["image_path"] == "/api/temp_images/dingtalk_abcd1234_1.png?sig=abc&exp=9"
    assert found[0]["diagram_id"] == _DIAGRAM_ID


def test_canvas_png_without_a_library_id_uses_the_file_stem() -> None:
    """A seminar PNG that was never saved to the library still has a stable id."""
    stem = "ab" * 16
    content = f"![草图](/temp_images/diagram_{stem}.png?sig=1)"
    found = diagrams_from_messages([(5, content)])
    assert found == [
        {
            "preview_id": f"diagram_{stem}",
            "label": "草图",
            "message_id": 5,
            "image_path": f"/temp_images/diagram_{stem}.png?sig=1",
            "diagram_id": None,
        }
    ]


def test_mg_alt_without_a_temp_image_stays_in_artifacts() -> None:
    """A Dify line that only has ``![mg:uuid]`` is still a seminar diagram."""
    content = f"![mg:{_DIAGRAM_ID}](https://cdn.example/pic.png)"
    found = diagrams_from_messages([(7, content)])
    assert found == [
        {
            "preview_id": _DIAGRAM_ID,
            "label": "",
            "message_id": 7,
            "image_path": "https://cdn.example/pic.png",
            "diagram_id": _DIAGRAM_ID,
        }
    ]


def test_shelf_row_names_a_diagram_the_transcript_only_marked() -> None:
    """收入资源 leaves the shelf name when the chat line has no caption."""
    merged = merge_diagram_visuals(
        [
            {
                "preview_id": _DIAGRAM_ID,
                "label": "",
                "message_id": 7,
                "image_path": "https://cdn.example/pic.png",
                "diagram_id": _DIAGRAM_ID,
            }
        ],
        [
            {
                "preview_id": _DIAGRAM_ID,
                "label": "勾股定理的思维导图",
                "message_id": None,
                "image_path": "",
                "diagram_id": _DIAGRAM_ID,
            }
        ],
    )
    assert len(merged) == 1
    assert merged[0]["label"] == "勾股定理的思维导图"
    assert merged[0]["image_path"] == "https://cdn.example/pic.png"


def test_document_links_ignore_diagram_previews() -> None:
    """Word and PDF links are 文档. Diagram images are not."""
    content = (
        "[课时设计](https://files.example/lesson.docx)\n"
        "https://files.example/notes.pdf\n"
        "![图](/api/temp_images/dingtalk_abcd1234_1.png)"
    )
    found = documents_from_messages([(2, content)])
    assert [item["url"] for item in found] == [
        "https://files.example/lesson.docx",
        "https://files.example/notes.pdf",
    ]
    assert found[0]["title"] == "课时设计"
    assert found[1]["title"] == "notes.pdf"
