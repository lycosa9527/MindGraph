"""Build a teaching-design Word file from a flagged MindMate reply."""

from __future__ import annotations

from models.domain.auth import User
from services.dify.output_language_inputs import account_output_language
from services.mindmate.reply_docx import build_archived_reply_docx
from services.mindmate.reply_markdown_title import sanitize_docx_stem
from services.mindmate.teaching_design_flag import teaching_instruction_from_request
from services.utils.error_types import FILE_IO_ERRORS

MAX_TEACHING_DESIGN_MARKDOWN_CHARS = 200_000
_BUILD_ERRORS = FILE_IO_ERRORS


class TeachingDesignBuildError(ValueError):
    """Raised when a teaching-design reply cannot become a Word file."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


def _user_id(user: User) -> int | None:
    raw_id = getattr(user, "id", None)
    if raw_id is None:
        return None
    return int(raw_id)


async def build_teaching_design_docx(
    user: User,
    assistant_markdown: str,
    reply_kind: str | None,
    user_prompt: str | None,
) -> tuple[bytes, str]:
    """Return DOCX bytes and a download filename for a flagged teaching-design reply."""
    markdown = assistant_markdown.strip()
    if len(markdown) > MAX_TEACHING_DESIGN_MARKDOWN_CHARS:
        raise TeachingDesignBuildError("teaching_design_too_large")
    if not teaching_instruction_from_request(reply_kind, markdown):
        raise TeachingDesignBuildError("teaching_design_not_flagged")
    try:
        docx_bytes, filename = await build_archived_reply_docx(
            markdown,
            user_prompt=user_prompt,
            user_id=_user_id(user),
            organization_id=getattr(user, "organization_id", None),
            output_language=account_output_language(user),
        )
    except ValueError as exc:
        reason = str(exc)
        if reason == "reply_too_large":
            raise TeachingDesignBuildError("teaching_design_too_large") from exc
        raise TeachingDesignBuildError("teaching_design_build_failed") from exc
    except _BUILD_ERRORS as exc:
        raise TeachingDesignBuildError("teaching_design_build_failed") from exc
    filename = f"{sanitize_docx_stem(filename.removesuffix('.docx'), 'teaching-design')}.docx"
    return docx_bytes, filename
