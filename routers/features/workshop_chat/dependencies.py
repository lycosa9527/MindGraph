"""
Workshop Chat Access Control
===============================

Reusable access-control helpers inspired by Zulip's
``zerver/lib/streams.py`` (``access_stream_by_id``, etc.) and
``zerver/decorator.py`` (``require_realm_admin``).

Every endpoint that touches a channel or DM partner calls these helpers
instead of ad-hoc HTTPException checks, ensuring consistent org isolation
across the entire module.

Channel type rules:
- ``announce``: org_id is NULL, visible to all, admin-only posting.
- ``public``: org-scoped, all org members can read/join.
- ``private``: org-scoped, membership required for read/write.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.workshop_chat import ChatChannel, ChatMessage
from services.auth.expert_school_binding import (
    list_bound_org_ids,
    user_is_bound_to_org,
    users_linked_by_expert_binding,
)
from services.features.workshop_chat.group_lesson_membership import (
    ensure_lesson_membership_if_group_member,
)
from utils.auth import (
    can_moderate_workshop_channel,
    is_admin,
    is_admin_or_manager,
    is_bound_school_account,
    is_manager,
)


def get_effective_org_id(
    current_user: User,
    requested_org_id: Optional[int] = None,
) -> int:
    """Resolve the effective organization ID.

    Admins may override to view another org's data.
    Raises 400 if the user has no organization.
    """
    if requested_org_id is not None and is_admin(current_user):
        return requested_org_id
    if not current_user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not part of an organization",
        )
    return current_user.organization_id


async def resolve_social_org_id(
    db: AsyncSession,
    current_user: User,
    requested_org_id: Optional[int] = None,
) -> int:
    """Organization for contacts, channels, and presence.

    Admins may pass another school. An expert with no home school uses a
    bound school. Teachers keep ``get_effective_org_id`` behavior.
    """
    if requested_org_id is not None and is_admin(current_user):
        return requested_org_id
    home = current_user.organization_id
    if home is not None and (requested_org_id is None or requested_org_id == home):
        return int(home)
    if is_bound_school_account(current_user):
        bound = await list_bound_org_ids(db, int(current_user.id))
        if requested_org_id is not None and requested_org_id in bound:
            return requested_org_id
        if requested_org_id is None and bound:
            return bound[0]
    if home is not None:
        return int(home)
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="User is not part of an organization",
    )


async def presence_org_ids_for_user(
    db: AsyncSession,
    current_user: User,
    requested_org_id: Optional[int] = None,
) -> list[int]:
    """Schools whose contact lists should show this user as online."""
    try:
        effective = await resolve_social_org_id(db, current_user, requested_org_id)
    except HTTPException:
        effective = None
    org_ids: list[int] = []
    if effective is not None:
        org_ids.append(effective)
    if is_bound_school_account(current_user):
        for org_id in await list_bound_org_ids(db, int(current_user.id)):
            if org_id not in org_ids:
                org_ids.append(org_id)
    return org_ids


async def users_may_direct_message(db: AsyncSession, left: User, right: User) -> bool:
    """True when these two users may exchange a direct message.

    Same ``organization_id`` still matches, including two users with no school.
    An expert binding is an extra link and does not open every DM that expert sends.
    """
    if left.organization_id == right.organization_id:
        return True
    return await users_linked_by_expert_binding(db, left, right)


async def access_channel(
    db: AsyncSession,
    channel_id: int,
    current_user: User,
) -> ChatChannel:
    """Get a channel and verify the user has read access.

    - Announce channels: readable by everyone.
    - Public channels: user's org must match channel's org (admins bypass).
    - Private channels: same org check + membership required.
    """
    result = await db.execute(
        select(ChatChannel).where(
            ChatChannel.id == channel_id,
            ChatChannel.is_archived.is_(False),
        )
    )
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Channel not found",
        )

    if channel.channel_type == "announce":
        return channel

    same_school = channel.organization_id == current_user.organization_id
    bound_expert = (
        not same_school
        and channel.organization_id is not None
        and is_bound_school_account(current_user)
        and await user_is_bound_to_org(db, int(current_user.id), int(channel.organization_id))
    )
    if not same_school and not bound_expert and not is_admin(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not your organization",
        )

    if channel.channel_type == "private":
        if not await ensure_lesson_membership_if_group_member(
            db,
            channel_id,
            current_user.id,
        ) and not is_admin(current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This channel is private",
            )

    return channel


async def access_channel_message(
    db: AsyncSession,
    message_id: int,
    current_user: User,
) -> tuple[ChatMessage, ChatChannel]:
    """Load a channel message and apply the same org rules as ``access_channel``.

    Foreign-school rows are 403 (or 404 when RLS hides them). Announce
    messages stay readable for every workshop user.
    """
    result = await db.execute(select(ChatMessage).where(ChatMessage.id == message_id))
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    channel = await access_channel(db, message.channel_id, current_user)
    return message, channel


def require_post_permission(
    channel: ChatChannel,
    current_user: User,
) -> None:
    """Raise 403 if the user cannot post in this channel.

    - Announce channels: admin-only.
    - Posting policy 'managers': only managers/admins can post.
    - Posting policy 'everyone' on a public channel: any org member may
      post without joining (membership is skipped by
      ``require_membership_unless_open_post``).
    - Posting policy 'members_only': channel members only.
    """
    if channel.channel_type == "announce":
        if not is_admin(current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only admins can post in announcement channels",
            )
        return

    if channel.posting_policy == "managers":
        if not is_manager(current_user) and not is_admin(current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only managers can post in this channel",
            )


async def require_membership(
    db: AsyncSession,
    channel_id: int,
    user_id: int,
) -> None:
    """Raise 403 if the user is not a member of the channel.

    Analogous to checking ``Subscription`` existence in Zulip.
    """
    if not await ensure_lesson_membership_if_group_member(db, channel_id, user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You must join this channel first",
        )


async def require_membership_unless_announce(
    db: AsyncSession,
    channel: ChatChannel,
    user_id: int,
) -> None:
    """Require channel subscription except for global announce channels.

    Announce channels are readable (and postable per policy) without a
    ``ChannelMember`` row, matching :func:`access_channel`.
    """
    if channel.channel_type == "announce":
        return
    await require_membership(db, channel.id, user_id)


async def require_membership_unless_open_post(
    db: AsyncSession,
    channel: ChatChannel,
    user_id: int,
) -> None:
    """Require membership to post, except announce or public ``everyone``.

    Public channels with ``posting_policy == 'everyone'`` allow any org
    member (already checked by ``access_channel``) to post without joining.
    """
    if channel.channel_type == "announce":
        return
    if channel.channel_type == "public" and channel.posting_policy == "everyone":
        return
    await require_membership(db, channel.id, user_id)


BATCH_MESSAGE_ID_CAP = 100


def parse_batch_message_ids(ids: str) -> list[int]:
    """Parse a comma-separated id list and cap it."""
    parsed: list[int] = []
    for raw in ids.split(","):
        token = raw.strip()
        if not token.isdigit():
            continue
        parsed.append(int(token))
        if len(parsed) >= BATCH_MESSAGE_ID_CAP:
            break
    return parsed


async def filter_accessible_message_ids(
    db: AsyncSession,
    current_user: User,
    message_ids: list[int],
) -> list[int]:
    """Keep message ids the user may read (same rules as ``access_channel_message``)."""
    visible: list[int] = []
    for message_id in message_ids:
        try:
            await access_channel_message(db, message_id, current_user)
        except HTTPException:
            continue
        visible.append(message_id)
    return visible


def require_channel_manager(
    current_user: User,
    channel: ChatChannel,
) -> None:
    """Raise 403 unless the user can manage this channel (Zulip-style).

    Realm admins (``is_admin``), org managers for org channels, or the user
    who created the channel may update settings. Global announce channels
    require a full admin.
    """
    if channel.channel_type == "announce":
        if not is_admin(current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only admins can manage announcement channels",
            )
        return

    if channel.organization_id != current_user.organization_id and not is_admin(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission denied",
        )
    if can_moderate_workshop_channel(current_user, channel):
        return
    if channel.created_by == current_user.id:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Permission denied",
    )


def require_channel_remove(
    current_user: User,
    channel: ChatChannel,
) -> None:
    """Raise 403 unless the user may archive or permanently delete this channel.

    School admins and superadmins may remove global announce channels so
    duplicate 系统公告 rows can be cleaned up. Other channels use
    ``require_channel_manager``.
    """
    if channel.channel_type == "announce":
        if not is_admin_or_manager(current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only admins can archive or delete announcement channels",
            )
        return
    require_channel_manager(current_user, channel)


async def access_dm_partner(
    db: AsyncSession,
    current_user: User,
    partner_id: int,
) -> User:
    """Get a DM partner and verify same-org membership.

    Returns the partner ``User`` on success.
    """
    partner_result = await db.execute(select(User).where(User.id == partner_id))
    partner = partner_result.scalar_one_or_none()
    if not partner:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    if not await users_may_direct_message(db, current_user, partner):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot message users outside your organization",
        )
    return partner
