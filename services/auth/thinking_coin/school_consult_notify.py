"""School consultation form → WeCom notification adapter."""

from __future__ import annotations

from models.domain.auth import User
from services.auth.thinking_coin.school_consult_validation import format_consult_topics_for_notify
from services.integrations.wecom import PROFILE_SCHOOL_CONSULT, WeComMessage, WeComNotifyResult, notify


def _user_display_name(user: User) -> str:
    for attr in ("display_name", "name", "username", "phone"):
        value = getattr(user, attr, None)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return str(getattr(user, "id", ""))


async def send_school_consult_notification(
    *,
    name: str,
    phone: str,
    organization: str,
    note: str | None,
    topics: list[str],
    user: User | None,
    org_name: str | None,
) -> WeComNotifyResult:
    """Build and send consultation lead to the school_consult WeCom profile."""
    fields: dict[str, str] = {
        "姓名": name,
        "电话": phone,
        "咨询主题": format_consult_topics_for_notify(topics),
    }
    if organization.strip():
        fields["学校/机构"] = organization.strip()
    if user is not None:
        fields["MindGraph用户ID"] = str(getattr(user, "id", ""))
        fields["MindGraph账号"] = _user_display_name(user)
    else:
        fields["来源"] = "登录页联系我们（未登录）"
    if org_name:
        fields["所属组织"] = org_name
    if note and note.strip():
        fields["补充说明"] = note.strip()

    message = WeComMessage(title="咨询预约", fields=fields)
    return await notify(PROFILE_SCHOOL_CONSULT, message)


def map_notify_result_to_http_status(result: WeComNotifyResult) -> tuple[int, str]:
    """Map notify result to HTTP status code and detail string."""
    if result.not_configured:
        return 503, "School consultation notifications are not configured"
    if result.ok:
        return 200, "ok"
    return 502, "Failed to deliver school consultation notification"
