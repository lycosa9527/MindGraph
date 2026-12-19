"""
Email a dedicated diagram share link through Resend.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import html
import logging
import os
from typing import Any, Optional

from fastapi import Request
from sqlalchemy import select

from models.domain.auth import Organization, OrganizationExpertBinding, User
from models.domain.diagram_share_links import DiagramShareLink
from models.domain.diagram_shares import DiagramShare
from models.domain.diagrams import Diagram
from services.diagram_shares.access import current_grantee_ids
from services.diagram_shares.link_rules import link_grants_edit
from services.diagram_shares.links import ensure_share_link
from services.infrastructure.resend_mail import resend_mail_ready, send_resend_email
from services.utils.error_types import DATABASE_ERRORS
from utils.auth.school_public_host import school_origin_from_request_host, this_process_serves_school_hosts
from utils.db.session_open import system_rls_session, user_rls_session
from utils.public_hosts import rewrite_legacy_public_origin
from utils.public_https_url import (
    is_loopback_host,
    normalize_external_base_url,
    strip_leading_http_schemes,
    upgrade_public_http_url,
)

logger = logging.getLogger(__name__)

_DIAGRAM_TYPE_LABELS = {
    "zh": {
        "mindmap": "思维导图",
        "mind_map": "思维导图",
        "circle_map": "圆圈图",
        "bubble_map": "气泡图",
        "double_bubble_map": "双气泡图",
        "tree_map": "树形图",
        "brace_map": "括号图",
        "flow_map": "流程图",
        "multi_flow_map": "复流程图",
        "bridge_map": "桥形图",
        "concept_map": "概念图",
    },
    "en": {
        "mindmap": "mind map",
        "mind_map": "mind map",
        "circle_map": "circle map",
        "bubble_map": "bubble map",
        "double_bubble_map": "double bubble map",
        "tree_map": "tree map",
        "brace_map": "brace map",
        "flow_map": "flow map",
        "multi_flow_map": "multi-flow map",
        "bridge_map": "bridge map",
        "concept_map": "concept map",
    },
}


def invite_language(recipient_language: Optional[str], owner_language: Optional[str]) -> str:
    """English when the recipient or owner UI language is English, else Chinese."""
    raw = (recipient_language or "").strip() or (owner_language or "").strip()
    lowered = raw.lower()
    if lowered.startswith("en"):
        return "en"
    return "zh"


def diagram_type_label(language: str, diagram_type: str) -> str:
    """Human label for a stored diagram type."""
    labels = _DIAGRAM_TYPE_LABELS["en" if language == "en" else "zh"]
    cleaned = (diagram_type or "").strip()
    if cleaned in labels:
        return labels[cleaned]
    return "diagram" if language == "en" else "图示"


def share_invite_copy(
    *,
    language: str,
    sharer_name: str,
    school_name: str,
    diagram_type: str,
    diagram_title: str,
    share_url: str,
    can_edit: bool,
) -> tuple[str, str, str]:
    """Return subject, HTML body, and plain-text body for one invite."""
    type_label = diagram_type_label(language, diagram_type)
    school = (school_name or "").strip()
    safe_sharer = html.escape(sharer_name)
    safe_school = html.escape(school)
    safe_type = html.escape(type_label)
    safe_title = html.escape(diagram_title)
    safe_url = html.escape(share_url, quote=True)
    if language == "en":
        action = "edit" if can_edit else "view"
        who = f"{sharer_name} from {school}" if school else sharer_name
        safe_who = f"{safe_sharer} from {safe_school}" if school else safe_sharer
        subject = f"Welcome: {who} invited you to {action} “{diagram_title}”"
        text = (
            "Welcome to MindGraph.\n\n"
            f"{who} is sharing a {type_label} with you. "
            f"The topic is “{diagram_title}”, and you are invited to {action} it.\n\n"
            f"Open this link to {action} it:\n{share_url}\n"
        )
        html_body = (
            "<p>Welcome to MindGraph.</p>"
            f"<p>{safe_who} is sharing a {safe_type} with you. "
            f"The topic is “{safe_title}”, and you are invited to {action} it.</p>"
            f'<p>Open this link to {action} it: <a href="{safe_url}">{safe_url}</a></p>'
        )
        return subject, html_body, text
    action = "编辑" if can_edit else "查看"
    who = f"{sharer_name} from {school}" if school else sharer_name
    safe_who = f"{safe_sharer} from {safe_school}" if school else safe_sharer
    subject = f"欢迎：{who}邀请你{action}{diagram_title}"
    text = (
        "欢迎使用 MindGraph。\n\n"
        f"{who} 正在与你分享一张{type_label}，主题是{diagram_title}，并邀请你{action}。\n\n"
        f"请打开以下链接{action}：\n{share_url}\n"
    )
    html_body = (
        "<p>欢迎使用 MindGraph。</p>"
        f"<p>{safe_who} 正在与你分享一张{safe_type}，主题是{safe_title}，并邀请你{action}。</p>"
        f'<p>请打开以下链接{action}：<a href="{safe_url}">{safe_url}</a></p>'
    )
    return subject, html_body, text


def share_invite_origin(request: Request) -> str:
    """Public origin for the share URL, keeping school hosts and loopback."""
    host_header = (request.headers.get("Host") or request.url.netloc or "").strip()
    if this_process_serves_school_hosts():
        school_origin = school_origin_from_request_host(host_header)
        if school_origin:
            return school_origin
    hostname = host_header.split(":")[0]
    if is_loopback_host(hostname):
        proto_header = request.headers.get("X-Forwarded-Proto") or request.url.scheme or "http"
        protocol = proto_header.split(",")[0].strip()
        return f"{protocol or 'http'}://{host_header}".rstrip("/")
    external_base = normalize_external_base_url(os.getenv("EXTERNAL_BASE_URL", ""))
    if external_base:
        return rewrite_legacy_public_origin(external_base)
    forwarded_proto = (request.headers.get("X-Forwarded-Proto") or "").strip()
    forwarded_raw = (request.headers.get("X-Forwarded-Host") or "").split(",")[0]
    forwarded_host = strip_leading_http_schemes(forwarded_raw).strip()
    if forwarded_proto and forwarded_host:
        built = upgrade_public_http_url(f"{forwarded_proto}://{forwarded_host}").rstrip("/")
        return rewrite_legacy_public_origin(built)
    protocol = request.url.scheme or "https"
    built = upgrade_public_http_url(f"{protocol}://{host_header}").rstrip("/")
    return rewrite_legacy_public_origin(built)


def _display_name(user: User) -> str:
    name = (getattr(user, "name", None) or "").strip()
    if name:
        return name[:80]
    return f"User {user.id}"


async def _diagram_invite_fields(owner: User, diagram_id: str) -> Optional[tuple[str, str]]:
    async with user_rls_session(int(owner.id), getattr(owner, "organization_id", None)) as db:
        try:
            result = await db.execute(
                select(Diagram.title, Diagram.diagram_type).where(
                    Diagram.id == diagram_id,
                    Diagram.user_id == owner.id,
                    Diagram.is_deleted.is_(False),
                )
            )
            row = result.one_or_none()
        except DATABASE_ERRORS as exc:
            logger.warning("[DiagramShareInvite] title failed diagram=%s: %s", diagram_id, exc)
            return None
    if row is None:
        return None
    title = str(row[0] or "").strip()[:200]
    diagram_type = str(row[1] or "").strip()
    return title, diagram_type


async def _school_name(owner: User) -> str:
    org_id = getattr(owner, "organization_id", None)
    if org_id is None:
        return ""
    async with system_rls_session() as db:
        try:
            result = await db.execute(select(Organization).where(Organization.id == int(org_id)))
            org = result.scalar_one_or_none()
        except DATABASE_ERRORS as exc:
            logger.warning("[DiagramShareInvite] school failed org=%s: %s", org_id, exc)
            return ""
    if org is None:
        return ""
    display = (getattr(org, "display_name", None) or "").strip()
    if display:
        return display[:200]
    return (getattr(org, "name", None) or "").strip()[:200]


async def _grant_recipient(owner: User, diagram_id: str, recipient: User, can_edit: bool) -> bool:
    async with user_rls_session(int(owner.id), getattr(owner, "organization_id", None)) as db:
        try:
            existing = await db.execute(
                select(DiagramShare).where(
                    DiagramShare.diagram_id == diagram_id,
                    DiagramShare.grantee_user_id == int(recipient.id),
                )
            )
            row = existing.scalar_one_or_none()
            if row is None:
                db.add(
                    DiagramShare(
                        diagram_id=diagram_id,
                        grantee_user_id=int(recipient.id),
                        shared_by_user_id=int(owner.id),
                        can_edit=can_edit,
                        via_link=False,
                    )
                )
            else:
                row.via_link = False
                row.can_edit = can_edit
            await db.commit()
            return True
        except DATABASE_ERRORS as exc:
            await db.rollback()
            logger.warning("[DiagramShareInvite] grant failed diagram=%s: %s", diagram_id, exc)
            return False


async def _recipient_by_email(email: str) -> Optional[User]:
    async with system_rls_session() as db:
        try:
            result = await db.execute(select(User).where(User.email == email))
            return result.scalar_one_or_none()
        except DATABASE_ERRORS as exc:
            logger.warning("[DiagramShareInvite] recipient lookup failed: %s", exc)
            return None


async def _recipient_can_receive_grant(owner: User, recipient: User) -> bool:
    if not bool(getattr(recipient, "is_active", True)):
        return False
    owner_org = getattr(owner, "organization_id", None)
    if owner_org is None:
        return False
    recipient_org = getattr(recipient, "organization_id", None)
    if recipient_org is not None and int(recipient_org) == int(owner_org):
        return True
    async with system_rls_session() as db:
        try:
            bound = await db.execute(
                select(OrganizationExpertBinding.user_id).where(
                    OrganizationExpertBinding.organization_id == int(owner_org),
                    OrganizationExpertBinding.user_id == int(recipient.id),
                )
            )
            return bound.scalar_one_or_none() is not None
        except DATABASE_ERRORS as exc:
            logger.warning("[DiagramShareInvite] grant check failed user=%s: %s", recipient.id, exc)
            return False


async def _link_can_edit(owner: User, diagram_id: str) -> bool:
    async with user_rls_session(int(owner.id), getattr(owner, "organization_id", None)) as db:
        try:
            result = await db.execute(
                select(DiagramShareLink.permission).where(DiagramShareLink.diagram_id == diagram_id)
            )
            permission = result.scalar_one_or_none()
        except DATABASE_ERRORS as exc:
            logger.warning("[DiagramShareInvite] permission failed diagram=%s: %s", diagram_id, exc)
            return False
    return link_grants_edit(str(permission or ""))


async def send_share_invite_email(
    owner: User,
    diagram_id: str,
    to_email: str,
    request: Request,
) -> tuple[bool, str, Optional[dict[str, Any]]]:
    """Email the dedicated share link, then grant a same-school account when possible."""
    if not resend_mail_ready():
        return False, "not_configured", None
    payload, error = await ensure_share_link(owner, diagram_id)
    if payload is None:
        return False, error or "failed", None
    fields = await _diagram_invite_fields(owner, diagram_id)
    if fields is None:
        return False, "missing", None
    title, diagram_type = fields
    school_name = await _school_name(owner)
    owner_email = (getattr(owner, "email", None) or "").strip().lower()
    if owner_email and owner_email == to_email:
        return False, "self", None
    recipient = await _recipient_by_email(to_email)
    if recipient is not None and int(recipient.id) == int(owner.id):
        return False, "self", None
    can_edit = await _link_can_edit(owner, diagram_id)
    origin = share_invite_origin(request)
    path = str(payload.get("path") or "")
    share_url = f"{origin}{path if path.startswith('/') else '/' + path}"
    recipient_language = getattr(recipient, "ui_language", None) if recipient is not None else None
    language = invite_language(recipient_language, getattr(owner, "ui_language", None))
    if not title:
        title = "Untitled diagram" if language == "en" else "未命名图示"
    subject, html_body, text = share_invite_copy(
        language=language,
        sharer_name=_display_name(owner),
        school_name=school_name,
        diagram_type=diagram_type,
        diagram_title=title,
        share_url=share_url,
        can_edit=can_edit,
    )
    sent = await send_resend_email(to_email=to_email, subject=subject, html=html_body, text=text)
    if not sent:
        return False, "send_failed", None
    granted_id: Optional[int] = None
    if recipient is not None and await _recipient_can_receive_grant(owner, recipient):
        if await current_grantee_ids(owner, diagram_id) is None:
            logger.warning("[DiagramShareInvite] grant skipped after send diagram=%s", diagram_id)
        elif await _grant_recipient(owner, diagram_id, recipient, can_edit):
            granted_id = int(recipient.id)
        else:
            logger.warning(
                "[DiagramShareInvite] grant failed after send diagram=%s user=%s",
                diagram_id,
                recipient.id,
            )
    refreshed, _refresh_error = await ensure_share_link(owner, diagram_id)
    if refreshed is None:
        refreshed = payload
    if granted_id is not None:
        refreshed["granted_user_id"] = granted_id
    return True, "", refreshed
