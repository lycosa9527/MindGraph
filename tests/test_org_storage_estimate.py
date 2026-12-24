"""Tests for organization storage estimate helpers."""

from utils.auth.org_cos_storage import (
    parse_classroom_slide_id,
    parse_classroom_transcript_owner,
    parse_diagram_preview_hex,
    parse_dingtalk_preview_id,
    parse_document_markdown_object_id,
    parse_course_resource_user_id,
    parse_learning_space_user_id,
    parse_org_avatar_org_id,
    parse_showcase_post_id,
    parse_training_logical_key,
    parse_user_avatar_user_id,
    parse_workshop_logical_key,
    parse_zhihui_generation_id,
    seminar_logical_key_from_object,
)
from utils.auth.org_oss_storage import parse_oss_knowledge_user_id
from utils.auth.org_storage_estimate import _column_bytes_fn, _merge_org_maps, empty_storage_breakdown
from utils.auth.org_vod_storage import size_bytes_from_media_info


def test_column_bytes_fn_uses_pg_on_postgresql():
    """Test column bytes fn uses pg on postgresql."""
    assert _column_bytes_fn("postgresql").__name__ == "pg_column_bytes"


def test_column_bytes_fn_falls_back_off_postgresql():
    """Test column bytes fn falls back off postgresql."""
    assert _column_bytes_fn("sqlite").__name__ == "text_fallback_bytes"


def test_empty_storage_breakdown_includes_later_resource_fields():
    """Resource-space totals start at zero for every counted asset type."""
    breakdown = empty_storage_breakdown()
    assert breakdown["total_bytes"] == 0
    assert breakdown["knowledge_bytes"] == 0
    assert breakdown["seminar_bytes"] == 0
    assert breakdown["seminar_cos_bytes"] == 0
    assert breakdown["seminar_text_bytes"] == 0
    assert breakdown["avatars_bytes"] == 0
    assert breakdown["workshop_cos_bytes"] == 0
    assert breakdown["training_cos_bytes"] == 0
    assert breakdown["temp_images_bytes"] == 0
    assert breakdown["training_bytes"] == 0
    assert breakdown["course_resource_bytes"] == 0
    assert breakdown["course_resource_db_bytes"] == 0
    assert breakdown["knowledge_markdown_bytes"] == 0
    assert breakdown["knowledge_markdown_fallback_bytes"] == 0
    assert breakdown["knowledge_oss_bytes"] == 0
    assert breakdown["vod_bytes"] == 0
    assert breakdown["zhihui_text_bytes"] == 0
    assert breakdown["classroom_text_bytes"] == 0
    assert "clip_lessons_bytes" not in breakdown
    assert "clip_outputs_bytes" not in breakdown


def test_parse_user_avatar_user_id():
    """Photo avatar keys encode the owner user id."""
    prefix = "avatars/mindgraph"
    assert parse_user_avatar_user_id("avatars/mindgraph/users/42.png", prefix) == 42
    assert parse_user_avatar_user_id("avatars/mindgraph/users/42.jpg", prefix) is None


def test_parse_org_avatar_org_id():
    """School MindMate avatar keys encode the organization id."""
    prefix = "mindmate-avatars/mindgraph"
    assert parse_org_avatar_org_id("mindmate-avatars/mindgraph/orgs/8/avatar.png", prefix) == 8
    assert parse_org_avatar_org_id("mindmate-avatars/mindgraph/orgs/8/avatar.gif", prefix) == 8


def test_parse_learning_space_user_id():
    """Learning Space image keys start with the uploader user id."""
    prefix = "learning-space/mindgraph"
    key = "learning-space/mindgraph/2542/2026/10/11df8be0a3d2.png"
    assert parse_learning_space_user_id(key, prefix) == 2542


def test_parse_course_resource_user_id():
    """Course-resource keys start with the owner user id."""
    prefix = "course-resources/mindgraph"
    key = "course-resources/mindgraph/42/site-id/index.html"
    assert parse_course_resource_user_id(key, prefix) == 42
    breakdown = empty_storage_breakdown()
    assert breakdown["course_resource_bytes"] == 0


def test_seminar_source_and_preview_share_logical_key():
    """Seminar source files and Office preview PDFs share one logical key."""
    prefix = "mindmate/mindgraph"
    source = "mindmate/mindgraph/2026/11/0162cd91ab94_勾股定理-教学设计.docx"
    preview = f"{source}.preview.pdf"
    assert seminar_logical_key_from_object(source, prefix) == ("2026/11/0162cd91ab94_勾股定理-教学设计.docx")
    assert seminar_logical_key_from_object(preview, prefix) == ("2026/11/0162cd91ab94_勾股定理-教学设计.docx")


def test_parse_showcase_and_generation_ids():
    """Showcase and generated-image keys expose the row ids used for org mapping."""
    assert (
        parse_showcase_post_id(
            "showcase/mindgraph-mg/showcase/posts/108604c4-85d2-413a-9dcb-f4836a659ecd/thumbnail.png",
            "showcase/mindgraph-mg",
        )
        == "108604c4-85d2-413a-9dcb-f4836a659ecd"
    )
    assert (
        parse_zhihui_generation_id(
            "zhihui/mindgraph/zhihui/generations/104df6e3-fad2-41dd-8963-e8234a3fe53d.jpg",
            "zhihui/mindgraph",
        )
        == "104df6e3-fad2-41dd-8963-e8234a3fe53d"
    )
    assert (
        parse_classroom_slide_id(
            "zhihui/mindgraph/mind_classroom/generations/1b3ab9e9-6f63-44f5-b4f8-4cafe7d30de3.png",
            "zhihui/mindgraph",
        )
        == "1b3ab9e9-6f63-44f5-b4f8-4cafe7d30de3"
    )


def test_parse_document_markdown_object_id():
    """Converted markdown keys are UUID filenames under the documents prefix."""
    prefix = "documents/mindgraph"
    object_id = "0162cd91ab944e0f9c1a2b3c4d5e6f70"
    assert parse_document_markdown_object_id(f"{prefix}/{object_id}.md", prefix) == object_id
    assert parse_document_markdown_object_id(f"{object_id}.md", prefix) == object_id
    assert parse_document_markdown_object_id(f"{prefix}/notes.md", prefix) is None


def test_parse_classroom_transcripts_workshop_and_temp_images():
    """Classroom transcripts, workshop files, and temp previews expose owner keys."""
    prefix = "zhihui/mindgraph"
    assert parse_classroom_transcript_owner(
        "zhihui/mindgraph/mind_classroom/transcripts/1044/f4f239b9-1aef-4f1a-ae0c-1dcf126f3d21/canvas_tour.md",
        prefix,
    ) == ("user", "1044")
    assert parse_classroom_transcript_owner(
        "zhihui/mindgraph/mind_classroom/transcripts/00fe9930-cf01-4328-b3d8-08ee2127265d.md",
        prefix,
    ) == ("job", "00fe9930-cf01-4328-b3d8-08ee2127265d")
    assert (
        parse_workshop_logical_key(
            "workshop/mindgraph/2026/09/ba033fc6dec7_Xiaomi_Car.png",
            "workshop/mindgraph",
        )
        == "2026/09/ba033fc6dec7_Xiaomi_Car.png"
    )
    assert (
        parse_dingtalk_preview_id(
            "temp_images/mindgraph/dingtalk/dingtalk_000d92ff_1791953470.png",
            "temp_images/mindgraph",
        )
        == "000d92ff"
    )
    assert (
        parse_diagram_preview_hex(
            "temp_images/mindgraph/diagram/diagram_0107983877e9476c8268a0560e2a19de.png",
            "temp_images/mindgraph",
        )
        == "0107983877e9476c8268a0560e2a19de"
    )
    assert (
        parse_training_logical_key(
            "training/mindgraph/courses/11111111-1111-1111-1111-111111111111/videos/a.mp4",
            "training/mindgraph",
        )
        == "courses/11111111-1111-1111-1111-111111111111/videos/a.mp4"
    )


def test_parse_oss_knowledge_user_id():
    """Personal-knowledge OSS keys encode the owner user id."""
    assert parse_oss_knowledge_user_id("vibeflow/source/mindgraph/42/1/2/piece.md", "mindgraph") == 42
    assert parse_oss_knowledge_user_id("mindgraph/knowledge/toc/42/1/2.json", "mindgraph") == 42
    assert parse_oss_knowledge_user_id("backups/mindgraph/dump", "mindgraph") is None


def test_size_bytes_from_media_info():
    """VOD DescribeMediaInfos MetaData.Size is the stored media byte count."""
    assert size_bytes_from_media_info({"MetaData": {"Size": 2048}}) == 2048
    assert size_bytes_from_media_info({"MetaData": {}}) == 0


def test_merge_prefers_larger_seminar_cos_or_db_bytes():
    """Seminar totals keep COS originals plus previews, or DB sizes when COS is empty."""
    sql_maps = {
        "seminar_bytes": {7: 100},
        "seminar_text_bytes": {7: 10},
    }
    cos_larger = _merge_org_maps(sql_maps, {7: {"seminar_cos_bytes": 140}}, 7)
    assert cos_larger[7]["seminar_cos_bytes"] == 140
    assert cos_larger[7]["total_bytes"] == 150
    db_only = _merge_org_maps(sql_maps, {}, 7)
    assert db_only[7]["seminar_cos_bytes"] == 100
    assert db_only[7]["total_bytes"] == 110
    assert "clip_lessons_bytes" not in cos_larger[7]


def test_merge_counts_course_html_from_db_when_cos_is_empty():
    """互动网页 still count toward resource space from stored unpacked sizes."""
    sql_maps = {"course_resource_db_bytes": {7: 546}}
    db_only = _merge_org_maps(sql_maps, {}, 7)
    assert db_only[7]["course_resource_bytes"] == 546
    assert db_only[7]["total_bytes"] == 546
    cos_larger = _merge_org_maps(sql_maps, {7: {"course_resource_bytes": 600}}, 7)
    assert cos_larger[7]["course_resource_bytes"] == 600
    assert cos_larger[7]["total_bytes"] == 600
