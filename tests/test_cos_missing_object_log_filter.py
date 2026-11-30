"""Expected COS misses must not land in the error log."""

from __future__ import annotations

import logging

from services.infrastructure.utils.logging_config import CosMissingObjectLogFilter


def _record(message: str) -> logging.LogRecord:
    return logging.LogRecord(
        name="qcloud_cos.cos_client",
        level=logging.ERROR,
        pathname="",
        lineno=0,
        msg=message,
        args=(),
        exc_info=None,
    )


def test_cos_missing_object_filter_drops_expected_404_bodies() -> None:
    """NoSuchKey and NoSuchResource XML is a cache miss, not an error."""
    log_filter = CosMissingObjectLogFilter()
    missing_key = "<Error><Code>NoSuchKey</Code><Message>The specified key does not exist.</Message></Error>"
    missing_resource = "{'code': 'NoSuchResource', 'message': 'The Resource You Head Not Exist'}"
    real_failure = "put_object signature mismatch"

    assert log_filter.filter(_record(missing_key)) is False
    assert log_filter.filter(_record(missing_resource)) is False
    assert log_filter.filter(_record(real_failure)) is True
