"""Backfill real lesson rows and verify the pre-upgrade threshold is frozen."""

import runpy
from pathlib import Path

from sqlalchemy import JSON, create_engine, text

from alembic.migration import MigrationContext
from alembic.operations import Operations
from models.domain.training_center import TrainingCenterWatch
from services.features.training_center.coverage import LessonRequirement
from services.features.training_center.zgq_outline import COURSE_ID, SECTIONS


def test_interval_migration() -> None:
    """Use the edited duration, not the catalog length, and leave unrelated lessons untouched."""
    path = Path(__file__).resolve().parents[1] / "alembic/versions/rev_0201_training_center_coverage.py"
    revision = runpy.run_path(str(path))
    assert (revision["revision"], revision["down_revision"]) == ("0201", "0200")
    assert revision["_LESSONS"] == {section.lesson_id for section in SECTIONS}
    first = SECTIONS[0].lesson_id
    engine = create_engine("sqlite://")
    with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
        conn.exec_driver_sql("CREATE TABLE training_center_courses (id TEXT, outline_overrides JSON)")
        conn.exec_driver_sql("CREATE TABLE training_center_lessons (id TEXT, course_id TEXT, duration_ms INTEGER)")
        conn.exec_driver_sql("CREATE TABLE training_center_settings (id TEXT, watch_percent INTEGER)")
        conn.exec_driver_sql(
            "CREATE TABLE training_center_watches (lesson_id TEXT, credited_ms INTEGER, "
            "max_position_ms INTEGER, last_position_ms INTEGER)"
        )
        conn.exec_driver_sql(
            "INSERT INTO training_center_courses VALUES (?, ?)",
            (COURSE_ID, f'[{{"id":"{first}","duration_ms":10000}}]'),
        )
        conn.exec_driver_sql("INSERT INTO training_center_settings VALUES ('default', 80)")
        conn.exec_driver_sql(
            "INSERT INTO training_center_lessons VALUES (?, ?, 20000)", [(first, COURSE_ID), ("extra", COURSE_ID)]
        )
        conn.exec_driver_sql(
            "INSERT INTO training_center_watches VALUES (?, ?, ?, ?)",
            [
                (first, 8_000, 7_000, 500),
                (first, 7_999, 4_000, 4_000),
                (first, 3_000, 6_000, 5_000),
                (first, 0, 0, 0),
                ("extra", 8_000, 9_000, 200),
            ],
        )
        revision["upgrade"]()
        rows = conn.execute(
            text(
                "SELECT credited_ms, max_position_ms, last_position_ms, watched_ranges "
                "FROM training_center_watches ORDER BY rowid"
            ).columns(watched_ranges=JSON())
        ).all()
        assert rows == [
            (10_000, 10_000, 500, [[0, 10_000]]),
            (4_000, 4_000, 4_000, [[0, 4_000]]),
            (3_000, 6_000, 3_000, [[0, 3_000]]),
            (0, 0, 0, []),
            (8_000, 9_000, 200, None),
        ]
        conn.exec_driver_sql(
            "UPDATE training_center_watches SET watched_ranges = '[[0,3000],[7000,9000]]', "
            "max_position_ms = 9000, last_position_ms = 8000 WHERE rowid = 3"
        )
        revision["downgrade"]()
        assert conn.exec_driver_sql("SELECT * FROM training_center_watches WHERE rowid = 3").one() == (
            first,
            3_000,
            3_000,
            3_000,
        )
    engine.dispose()


def test_unmigrated_clock_does_not_bypass_the_quiz_threshold() -> None:
    """Only the migration can preserve old completions; NULL alone never grants access."""
    rule = LessonRequirement(10_000, 90, True)
    row = TrainingCenterWatch(credited_ms=9_000, max_position_ms=8_000, last_position_ms=8_000, session_id="")
    progress = rule.payload(row)
    assert not progress["video_complete"] and not progress["complete"]
    assert progress["watched_ranges"] == [[0, 8_000]]
    row.credited_ms = 8_999
    assert rule.payload(row)["credited_ms"] == 8_000
    row.credited_ms = 10_000
    row.watched_ranges = [[0, 9_499]]
    assert not rule.payload(row)["complete"]
    assert rule.payload(row)["first_gap_ms"] == 9_499
    assert not LessonRequirement(10_000, 50, True).video_complete(rule.clock(row))


def test_unique_coverage_threshold_and_completed_bookmark() -> None:
    """Only distinct milliseconds count; a completed ending no longer resumes at a skipped gap."""
    rule = LessonRequirement(10_001, 100, True)
    row = TrainingCenterWatch(
        credited_ms=10_001,
        max_position_ms=10_001,
        last_position_ms=10_001,
        watched_ranges=[[0, 4_500], [5_001, 10_001]],
        session_id="",
    )
    progress = rule.payload(row)
    assert progress["required_ms"] == 9_501
    assert progress["credited_ms"] == 9_500 and not progress["complete"]
    assert progress["resume_ms"] == 4_500
    row.watched_ranges = [[0, 4_501], [5_001, 10_001]]
    progress = rule.payload(row)
    assert progress["video_complete"] and not progress["complete"] and progress["resume_ms"] == 10_001
    row.quiz_score = 0
    assert rule.complete(row) and rule.payload(row)["complete"]
    assert progress["first_gap_ms"] == 4_501
    assert not LessonRequirement(0, 100, True).payload(None)["complete"]
