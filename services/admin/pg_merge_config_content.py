"""
PG merge entries for product data added after the 2026-09-18 allowlist.

Server-local tables stay in ``SKIP_TABLES``: alembic_version, gewe_*,
canvas_input_devices, client_shell_devices, admin_activity_log,
case_square_cover_jobs, and thinking_coin_settings.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any, Dict

# Orders start at 8 so these tables run after users, organizations, and diagrams.
CONTENT_MERGE_TABLES: Dict[str, Dict[str, Any]] = {
    "learning_pilot_teachers": {
        "order": 8,
        "pk_type": "serial",
        "dedup_key": "teacher_user_id",
        "fk_remaps": {
            "teacher_user_id": "users",
            "organization_id": "organizations",
            "created_by": "users",
        },
    },
    "learning_classes": {
        "order": 8,
        "pk_type": "serial",
        "dedup_key": "class_code",
        "fk_remaps": {
            "teacher_user_id": "users",
            "organization_id": "organizations",
        },
    },
    "organization_oauth_configs": {
        "order": 8,
        "pk_type": "serial",
        "dedup_key": "organization_id",
        "fk_remaps": {"organization_id": "organizations"},
    },
    "oauth_user_links": {
        "order": 8,
        "pk_type": "serial",
        "dedup_columns": ("organization_id", "provider", "external_id"),
        "fk_remaps": {"organization_id": "organizations", "user_id": "users"},
    },
    "organization_expert_bindings": {
        "order": 8,
        "pk_type": "natural",
        "pk_column": "organization_id",
        "dedup_columns": ("organization_id", "user_id"),
        "fk_remaps": {"organization_id": "organizations", "user_id": "users"},
    },
    "thinking_coin_earn_tasks": {
        "order": 8,
        "pk_type": "serial",
        "dedup_key": "slug",
        "fk_remaps": {},
    },
    "thinking_coin_wallets": {
        "order": 8,
        "pk_type": "natural",
        "pk_column": "user_id",
        "singleton_user": True,
        "fk_remaps": {"user_id": "users"},
    },
    "thinking_coin_ledger": {
        "order": 8,
        "pk_type": "serial",
        "dedup_columns": ("user_id", "created_at", "reason", "delta", "balance_after"),
        "fk_remaps": {"user_id": "users"},
    },
    "thinking_coin_checkins": {
        "order": 8,
        "pk_type": "serial",
        "dedup_columns": ("user_id", "checkin_date"),
        "fk_remaps": {"user_id": "users"},
    },
    "thinking_coin_daily_activity": {
        "order": 8,
        "pk_type": "serial",
        "dedup_columns": ("user_id", "task_slug", "activity_date"),
        "fk_remaps": {"user_id": "users"},
    },
    "vod_folders": {
        "order": 8,
        "pk_type": "uuid",
        "dedup_columns": ("organization_id", "name"),
        "fk_remaps": {"organization_id": "organizations"},
    },
    "training_courses": {
        "order": 8,
        "pk_type": "uuid",
        "fk_remaps": {"owner_id": "users"},
    },
    "zhihui_conversations": {
        "order": 8,
        "pk_type": "uuid",
        "fk_remaps": {"user_id": "users", "organization_id": "organizations"},
    },
    "mindmate_seminar_sessions": {
        "order": 8,
        "pk_type": "uuid",
        "dedup_key": "code",
        "fk_remaps": {"organization_id": "organizations", "owner_user_id": "users"},
    },
    "glasses_wearer_binds": {
        "order": 8,
        "pk_type": "uuid",
        "dedup_key": "owner_user_id",
        "fk_remaps": {"owner_user_id": "users", "organization_id": "organizations"},
    },
    "learning_sheet_tokens": {
        "order": 8,
        "pk_type": "uuid",
        "fk_remaps": {"owner_user_id": "users", "organization_id": "organizations"},
    },
    "mind_classroom_jobs": {
        "order": 8,
        "pk_type": "uuid",
        "fk_remaps": {"user_id": "users", "organization_id": "organizations"},
    },
    "kitty_one_sentence_sessions": {
        "order": 8,
        "pk_type": "uuid",
        "dedup_columns": ("user_id", "diagram_scope"),
        "fk_remaps": {
            "user_id": "users",
            "organization_id": "organizations",
            "diagram_id": "diagrams",
        },
    },
    "maite_problems": {
        "order": 8,
        "pk_type": "serial",
        "dedup_columns": ("user_id", "created_at", "source_type", "clean_text"),
        "fk_remaps": {"user_id": "users", "organization_id": "organizations"},
    },
    "maite_task_references": {
        "order": 8,
        "pk_type": "serial",
        "dedup_columns": ("task_kind", "task_id", "created_at"),
        "fk_remaps": {},
    },
    "learning_class_memberships": {
        "order": 9,
        "pk_type": "serial",
        "dedup_columns": ("class_id", "user_id"),
        "fk_remaps": {
            "class_id": "learning_classes",
            "user_id": "users",
            "organization_id": "organizations",
        },
    },
    "learning_assignments": {
        "order": 9,
        "pk_type": "serial",
        "dedup_columns": ("class_id", "created_by", "title", "created_at"),
        "fk_remaps": {
            "class_id": "learning_classes",
            "organization_id": "organizations",
            "created_by": "users",
        },
    },
    "vod_media": {
        "order": 9,
        "pk_type": "uuid",
        "dedup_columns": ("organization_id", "file_id"),
        "fk_remaps": {
            "organization_id": "organizations",
            "folder_id": "vod_folders",
            "owner_id": "users",
        },
    },
    "training_course_steps": {
        "order": 9,
        "pk_type": "uuid",
        "fk_remaps": {"course_id": "training_courses"},
    },
    "training_course_assets": {
        "order": 9,
        "pk_type": "uuid",
        "fk_remaps": {"course_id": "training_courses"},
    },
    "training_course_completions": {
        "order": 9,
        "pk_type": "natural",
        "pk_column": "user_id",
        "dedup_columns": ("user_id", "course_id"),
        "fk_remaps": {"user_id": "users", "course_id": "training_courses"},
    },
    "user_dropdown_items": {
        "order": 9,
        "pk_type": "uuid",
        "fk_remaps": {"course_id": "training_courses"},
    },
    "zhihui_generations": {
        "order": 9,
        "pk_type": "uuid",
        "fk_remaps": {
            "user_id": "users",
            "organization_id": "organizations",
            "conversation_id": "zhihui_conversations",
        },
    },
    "mind_classroom_slides": {
        "order": 9,
        "pk_type": "uuid",
        "dedup_columns": ("job_id", "slide_index"),
        "fk_remaps": {"job_id": "mind_classroom_jobs", "user_id": "users"},
    },
    "mindmate_seminar_messages": {
        "order": 9,
        "pk_type": "serial",
        "dedup_columns": ("session_id", "created_at", "sender_user_id", "role", "content"),
        "fk_remaps": {"session_id": "mindmate_seminar_sessions", "sender_user_id": "users"},
    },
    "mindmate_seminar_members": {
        "order": 9,
        "pk_type": "natural",
        "pk_column": "session_id",
        "dedup_columns": ("session_id", "user_id"),
        "fk_remaps": {"session_id": "mindmate_seminar_sessions", "user_id": "users"},
    },
    "mindmate_seminar_minutes_drafts": {
        "order": 9,
        "pk_type": "natural",
        "pk_column": "session_id",
        "dedup_columns": ("session_id", "user_id"),
        "fk_remaps": {"session_id": "mindmate_seminar_sessions", "user_id": "users"},
    },
    "kitty_one_sentence_turns": {
        "order": 9,
        "pk_type": "serial",
        "dedup_columns": ("scope", "turn_id"),
        "fk_remaps": {
            "session_id": "kitty_one_sentence_sessions",
            "user_id": "users",
            "organization_id": "organizations",
        },
    },
    "maite_inquiry_sessions": {
        "order": 9,
        "pk_type": "serial",
        "dedup_columns": ("user_id", "problem_id", "created_at", "version_no"),
        "fk_remaps": {
            "user_id": "users",
            "organization_id": "organizations",
            "problem_id": "maite_problems",
        },
        "self_ref": "original_session_id",
    },
    "maite_problem_analyses": {
        "order": 9,
        "pk_type": "serial",
        "dedup_columns": ("problem_id", "created_at"),
        "fk_remaps": {"problem_id": "maite_problems"},
    },
    "learning_submissions": {
        "order": 10,
        "pk_type": "serial",
        "dedup_columns": ("assignment_id", "student_user_id"),
        "fk_remaps": {
            "assignment_id": "learning_assignments",
            "student_user_id": "users",
            "organization_id": "organizations",
            "reviewed_by": "users",
        },
    },
    "learning_sheet_captures": {
        "order": 10,
        "pk_type": "serial",
        "dedup_columns": ("sheet_id", "owner_user_id", "created_at", "image_ref"),
        "fk_remaps": {
            "sheet_id": "learning_sheet_tokens",
            "owner_user_id": "users",
            "organization_id": "organizations",
        },
    },
    "learning_sheet_copies": {
        "order": 10,
        "pk_type": "serial",
        "dedup_columns": ("sheet_id", "seq"),
        "fk_remaps": {
            "sheet_id": "learning_sheet_tokens",
            "student_user_id": "users",
            "owner_user_id": "users",
            "organization_id": "organizations",
        },
    },
    "clip_lessons": {
        "order": 10,
        "pk_type": "uuid",
        "fk_remaps": {
            "organization_id": "organizations",
            "owner_id": "users",
            "vod_media_id": "vod_media",
        },
    },
    "mindmate_seminar_background_files": {
        "order": 10,
        "pk_type": "uuid",
        "fk_remaps": {
            "session_id": "mindmate_seminar_sessions",
            "uploader_user_id": "users",
            "source_message_id": "mindmate_seminar_messages",
        },
    },
    "mindmate_seminar_highlights": {
        "order": 10,
        "pk_type": "uuid",
        "fk_remaps": {
            "session_id": "mindmate_seminar_sessions",
            "created_by_user_id": "users",
            "message_id": "mindmate_seminar_messages",
        },
    },
    "mindmate_seminar_read_cursors": {
        "order": 10,
        "pk_type": "natural",
        "pk_column": "session_id",
        "dedup_columns": ("session_id", "user_id"),
        "fk_remaps": {
            "session_id": "mindmate_seminar_sessions",
            "user_id": "users",
            "last_read_message_id": "mindmate_seminar_messages",
        },
    },
    "maite_self_assessments": {
        "order": 10,
        "pk_type": "serial",
        "dedup_columns": ("session_id", "created_at"),
        "fk_remaps": {"session_id": "maite_inquiry_sessions"},
    },
    "maite_decompose_submissions": {
        "order": 10,
        "pk_type": "serial",
        "dedup_columns": ("session_id", "submitted_at"),
        "fk_remaps": {"session_id": "maite_inquiry_sessions"},
    },
    "maite_variant_tasks": {
        "order": 10,
        "pk_type": "serial",
        "dedup_columns": ("session_id", "variant_type", "created_at"),
        "fk_remaps": {"session_id": "maite_inquiry_sessions"},
    },
    "maite_session_reports": {
        "order": 10,
        "pk_type": "serial",
        "dedup_columns": ("session_id", "created_at"),
        "fk_remaps": {"session_id": "maite_inquiry_sessions"},
    },
    "maite_graph_node_progress": {
        "order": 10,
        "pk_type": "serial",
        "dedup_columns": ("user_id", "session_id", "graph_type", "node_name"),
        "fk_remaps": {"user_id": "users", "session_id": "maite_inquiry_sessions"},
    },
    "maite_prompt_runs": {
        "order": 10,
        "pk_type": "serial",
        "dedup_columns": ("prompt_id", "created_at", "task_type", "session_id"),
        "fk_remaps": {"user_id": "users", "session_id": "maite_inquiry_sessions"},
    },
    "clip_lesson_chapters": {
        "order": 11,
        "pk_type": "uuid",
        "dedup_columns": ("lesson_id", "start_ms"),
        "fk_remaps": {"lesson_id": "clip_lessons"},
    },
    "clip_lesson_slices": {
        "order": 11,
        "pk_type": "uuid",
        "fk_remaps": {"lesson_id": "clip_lessons"},
    },
    "clip_lesson_comments": {
        "order": 12,
        "pk_type": "serial",
        "dedup_columns": ("lesson_id", "user_id", "created_at", "body"),
        "fk_remaps": {"lesson_id": "clip_lessons", "user_id": "users"},
        "self_ref": "parent_id",
    },
    "maite_diagnosis_results": {
        "order": 11,
        "pk_type": "serial",
        "dedup_columns": ("session_id", "created_at"),
        "fk_remaps": {
            "session_id": "maite_inquiry_sessions",
            "decompose_submission_id": "maite_decompose_submissions",
        },
    },
    "maite_remedy_tasks": {
        "order": 12,
        "pk_type": "serial",
        "dedup_columns": ("session_id", "diagnosis_result_id", "block_type", "created_at"),
        "fk_remaps": {
            "session_id": "maite_inquiry_sessions",
            "diagnosis_result_id": "maite_diagnosis_results",
        },
    },
    "school_sso_identities": {
        "order": 8,
        "pk_type": "serial",
        "dedup_columns": ("school", "subject"),
        "fk_remaps": {"user_id": "users", "organization_id": "organizations"},
    },
    "organization_school_sso_configs": {
        "order": 8,
        "pk_type": "serial",
        "dedup_key": "organization_id",
        "fk_remaps": {"organization_id": "organizations"},
    },
    "thinking_coin_coupons": {
        "order": 8,
        "pk_type": "serial",
        "dedup_key": "code",
        "fk_remaps": {
            "redeemed_by_user_id": "users",
            "created_by_user_id": "users",
        },
    },
    "cert_questions": {
        "order": 8,
        "pk_type": "uuid",
        "fk_remaps": {},
    },
    "cert_exams": {
        "order": 8,
        "pk_type": "uuid",
        "fk_remaps": {},
    },
    "training_center_settings": {
        "order": 8,
        "pk_type": "string_pk",
        "pk_column": "id",
        "fk_remaps": {},
    },
    "training_center_courses": {
        "order": 8,
        "pk_type": "uuid",
        "fk_remaps": {},
    },
    "cert_attempts": {
        "order": 9,
        "pk_type": "uuid",
        "fk_remaps": {"exam_id": "cert_exams", "user_id": "users"},
    },
    "training_center_lessons": {
        "order": 9,
        "pk_type": "uuid",
        "fk_remaps": {
            "course_id": "training_center_courses",
            "vod_media_id": "vod_media",
        },
    },
    "cert_certificates": {
        "order": 10,
        "pk_type": "uuid",
        "dedup_key": "public_number",
        "fk_remaps": {
            "user_id": "users",
            "exam_id": "cert_exams",
            "attempt_id": "cert_attempts",
        },
    },
    "training_center_chapters": {
        "order": 10,
        "pk_type": "uuid",
        "fk_remaps": {"lesson_id": "training_center_lessons"},
    },
    "training_center_watches": {
        "order": 10,
        "pk_type": "natural",
        "pk_column": "user_id",
        "dedup_columns": ("user_id", "lesson_id"),
        "fk_remaps": {
            "user_id": "users",
            "lesson_id": "training_center_lessons",
        },
    },
    "training_center_activities": {
        "order": 10,
        "pk_type": "serial",
        "dedup_columns": ("user_id", "lesson_id", "kind", "occurred_at"),
        "fk_remaps": {
            "user_id": "users",
            "lesson_id": "training_center_lessons",
        },
    },
    "clip_lesson_analyses": {
        "order": 11,
        "pk_type": "string_pk",
        "pk_column": "recording",
        "fk_remaps": {
            "lesson_id": "clip_lessons",
            "claim_lesson_id": "clip_lessons",
        },
    },
}
