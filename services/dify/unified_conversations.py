"""
Unified MindMate conversation list (web + bound DingTalk MindBot identities).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import List, Optional, Tuple, Type

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from clients.dify import AsyncDifyClient
from clients.dify_exceptions import DifyAPIError, DifyConversationNotFoundError
from clients.dify_http_errors import dify_error_is_upstream_outage
from models.domain.auth import Organization, User
from services.dify.export.endpoints import (
    ExportDifyEndpoint,
    endpoints_for_target,
    resolve_endpoint_for_message_fetch,
)
from services.dify.export.target_resolution import build_user_dify_targets
from services.dify.export.transcript import ExportConversationSummary
from services.dify.export.types import UserTarget
from services.dify.org_mindmate_client import resolve_mindmate_dify_client
from utils.db.session_open import release_open_transaction, system_rls_session
from utils.dify_mindmate_user_id import mindmate_dify_user_id

logger = logging.getLogger(__name__)


class MindmateStreamDifyUserRejected(Exception):
    """Client named a Dify user key this account does not own."""


DEFAULT_LIST_TIMEOUT = int(os.getenv("DIFY_TIMEOUT", "300"))

dify_client_errors: Tuple[Type[Exception], ...] = (
    DifyAPIError,
    ConnectionError,
    TimeoutError,
    OSError,
    RuntimeError,
    ValueError,
    TypeError,
    KeyError,
)

try:
    from aiohttp import ClientError as _aiohttp_client_error
except ImportError:
    pass
else:
    dify_client_errors = dify_client_errors + (_aiohttp_client_error,)


@dataclass(frozen=True)
class UnifiedConversation:
    """One conversation row in the merged web + MindBot history list."""

    id: str
    name: str
    created_at: int
    updated_at: int
    channel: str
    dify_user: str
    server: int = 1
    mindbot_config_id: Optional[int] = None


async def _load_org(db: AsyncSession, org_id: int) -> Optional[Organization]:
    """Load an org across tenants without holding two pooled connections at once."""
    await release_open_transaction(db)
    async with system_rls_session() as system_db:
        return (await system_db.execute(select(Organization).where(Organization.id == org_id))).scalar_one_or_none()


def _client_for_endpoint(endpoint: ExportDifyEndpoint) -> AsyncDifyClient:
    return AsyncDifyClient(
        api_key=endpoint.api_key,
        api_url=endpoint.api_url,
        timeout=DEFAULT_LIST_TIMEOUT,
    )


async def _endpoints_for_target(
    db: AsyncSession,
    target: UserTarget,
    org_by_id: dict[int, Organization],
) -> List[ExportDifyEndpoint]:
    org_id = int(target.organization_id)
    if org_id > 0:
        org = org_by_id.get(org_id)
        if org is None:
            org = await _load_org(db, org_id)
            if org is not None:
                org_by_id[org_id] = org
        if org is not None:
            endpoint_items = await endpoints_for_target(
                org,
                channel=target.channel,
                dify_user=target.dify_user,
                db=db,
                strict_org=False,
            )
            if endpoint_items:
                return endpoint_items

    client = await resolve_mindmate_dify_client(db, org_id if org_id > 0 else None)
    return [
        ExportDifyEndpoint(
            organization_id=max(org_id, 0),
            source="org_server",
            server=1,
            mindbot_config_id=None,
            api_key=client.api_key,
            api_url=client.api_url,
        )
    ]


def _summary_from_dify_row(
    item: dict,
    target: UserTarget,
    endpoint: ExportDifyEndpoint,
) -> Optional[ExportConversationSummary]:
    conv_id = str(item.get("id") or "").strip()
    if not conv_id:
        return None
    created = int(item.get("created_at") or 0)
    updated = int(item.get("updated_at") or created)
    return ExportConversationSummary(
        conversation_id=conv_id,
        name=str(item.get("name") or ""),
        server=int(endpoint.server),
        organization_id=int(target.organization_id),
        dify_user=target.dify_user,
        user_id=target.user_id,
        user_label=target.label,
        channel=target.channel,
        mindbot_config_id=endpoint.mindbot_config_id,
        endpoint_source=endpoint.source,
        created_at=created,
        updated_at=updated,
    )


def _summary_dedupe_key(summary: ExportConversationSummary) -> str:
    return f"{summary.server}:{summary.dify_user}:{summary.conversation_id}"


def _summary_to_unified(summary: ExportConversationSummary) -> UnifiedConversation:
    return UnifiedConversation(
        id=summary.conversation_id,
        name=summary.name,
        created_at=summary.created_at,
        updated_at=summary.updated_at,
        channel=summary.channel,
        dify_user=summary.dify_user,
        server=int(summary.server),
        mindbot_config_id=summary.mindbot_config_id,
    )


_UNIFIED_LIST_MAX_PAGES = 20


async def _fetch_endpoint_summaries(
    client: AsyncDifyClient,
    target: UserTarget,
    endpoint: ExportDifyEndpoint,
    *,
    limit: int,
    max_pages: int,
) -> List[ExportConversationSummary]:
    """Walk Dify pages for one identity until the window or the source ends."""
    rows: List[ExportConversationSummary] = []
    last_id: Optional[str] = None
    for _page in range(max(1, max_pages)):
        result = await client.get_conversations(
            user_id=target.dify_user,
            last_id=last_id,
            limit=limit,
            sort_by="-updated_at",
        )
        data = result.get("data") or []
        for item in data:
            if not isinstance(item, dict):
                continue
            summary = _summary_from_dify_row(item, target, endpoint)
            if summary is not None:
                rows.append(summary)
        if not result.get("has_more") or not data:
            break
        next_last_id = data[-1].get("id") if isinstance(data[-1], dict) else None
        if not isinstance(next_last_id, str) or not next_last_id or next_last_id == last_id:
            break
        last_id = next_last_id
    return rows


async def _fetch_target_summaries_page(
    db: AsyncSession,
    target: UserTarget,
    org_by_id: dict[int, Organization],
    *,
    limit: int,
    max_pages: int = 1,
) -> List[ExportConversationSummary]:
    """Fetch conversations for one identity across all Dify endpoints."""
    endpoints = await _endpoints_for_target(db, target, org_by_id)
    if not endpoints:
        return []

    await release_open_transaction(db)
    merged: dict[str, ExportConversationSummary] = {}
    failures = 0
    last_error: Optional[BaseException] = None
    for endpoint in endpoints:
        try:
            client = _client_for_endpoint(endpoint)
            summaries = await _fetch_endpoint_summaries(
                client,
                target,
                endpoint,
                limit=limit,
                max_pages=max_pages,
            )
        except dify_client_errors as exc:
            failures += 1
            last_error = exc
            logger.warning(
                "[UnifiedConversations] list failed user=%s channel=%s server=%s: %s",
                target.dify_user,
                target.channel,
                endpoint.server,
                exc,
            )
            continue

        for summary in summaries:
            key = _summary_dedupe_key(summary)
            existing = merged.get(key)
            if existing is None or summary.updated_at >= existing.updated_at:
                merged[key] = summary

    if failures == len(endpoints) and last_error is not None:
        raise last_error
    return list(merged.values())


async def list_unified_conversations(
    db: AsyncSession,
    user: User,
    *,
    limit: int = 20,
    last_id: Optional[str] = None,
) -> Tuple[List[UnifiedConversation], bool]:
    """
    List conversations across web MindMate and bound MindBot Dify user keys.

    Fetches up to ``limit`` rows per identity and Dify endpoint, merges by
    ``updated_at``, and returns the newest ``limit`` rows. A ``last_id``
    cursor walks further pages of that merged list. Rows come only from
    the Dify apps configured now. A retired workflow's usage records are
    not added to this list.
    """
    targets = await build_user_dify_targets(db, user)
    if not targets:
        return [], False

    if len(targets) == 1 and last_id:
        target = targets[0]
        org_by_id: dict[int, Organization] = {}
        org_id = int(target.organization_id)
        if org_id > 0:
            org = await _load_org(db, org_id)
            if org is not None:
                org_by_id[org_id] = org
        endpoints = await _endpoints_for_target(db, target, org_by_id)
        if len(endpoints) == 1:
            client = _client_for_endpoint(endpoints[0])
            await release_open_transaction(db)
            result = await client.get_conversations(
                user_id=target.dify_user,
                last_id=last_id,
                limit=limit,
                sort_by="-updated_at",
            )
            rows = [
                _summary_to_unified(summary)
                for item in (result.get("data") or [])
                if isinstance(item, dict)
                for summary in [_summary_from_dify_row(item, target, endpoints[0])]
                if summary is not None
            ]
            return rows, bool(result.get("has_more", False))

    page_size = max(1, min(limit, 100))
    org_by_id = {}
    for org_id in {int(target.organization_id) for target in targets if int(target.organization_id) > 0}:
        org = await _load_org(db, org_id)
        if org is not None:
            org_by_id[org_id] = org

    flat: List[ExportConversationSummary] = []
    outages = 0
    last_outage: Optional[BaseException] = None
    max_pages = _UNIFIED_LIST_MAX_PAGES if last_id else 1
    for target in targets:
        try:
            endpoint_summaries = await _fetch_target_summaries_page(
                db,
                target,
                org_by_id,
                limit=page_size,
                max_pages=max_pages,
            )
        except dify_client_errors as exc:
            if isinstance(exc, DifyAPIError) and not dify_error_is_upstream_outage(exc):
                raise
            outages += 1
            last_outage = exc
            continue
        flat.extend(endpoint_summaries)

    if outages == len(targets) and last_outage is not None:
        if isinstance(last_outage, DifyAPIError):
            raise last_outage
        raise DifyAPIError("HTTP 502", status_code=502) from last_outage

    ordered = sorted(flat, key=lambda row: row.updated_at, reverse=True)
    if last_id:
        cursor = next(
            (index for index, row in enumerate(ordered) if row.conversation_id == last_id),
            None,
        )
        ordered = ordered[cursor + 1 :] if cursor is not None else []
    page = ordered[:page_size]
    has_more = len(ordered) > page_size
    mindbot_count = sum(1 for row in page if row.channel == "mindbot")
    logger.info(
        "[UnifiedConversations] listed user=%s targets=%d rows=%d mindbot=%d",
        getattr(user, "id", "?"),
        len(targets),
        len(page),
        mindbot_count,
    )
    return [_summary_to_unified(row) for row in page], has_more


def _ordered_dify_targets(targets: List[UserTarget]) -> List[UserTarget]:
    """Probe web identities before MindBot keys (common case, stable ordering)."""
    return sorted(targets, key=lambda target: (0 if target.channel == "web" else 1, target.dify_user))


async def _resolve_endpoint_for_conversation(
    db: AsyncSession,
    target: UserTarget,
    conversation_id: str,
    dify_user: str,
    *,
    server_hint: Optional[int] = None,
    mindbot_config_id_hint: Optional[int] = None,
) -> Optional[ExportDifyEndpoint]:
    org_id = int(target.organization_id)
    org: Optional[Organization] = None
    if org_id > 0:
        org = await _load_org(db, org_id)
        if org is None:
            return None
        if server_hint is not None or mindbot_config_id_hint is not None:
            endpoint = await resolve_endpoint_for_message_fetch(
                db,
                org,
                channel=target.channel,
                server=int(server_hint or 1),
                mindbot_config_id=mindbot_config_id_hint,
                dify_user=dify_user,
                strict_org=False,
            )
            if endpoint is not None:
                return endpoint
    org_by_id: dict[int, Organization] = {}
    if org is not None:
        org_by_id[org_id] = org
    endpoints = await _endpoints_for_target(db, target, org_by_id)
    await release_open_transaction(db)
    for endpoint in endpoints:
        try:
            client = _client_for_endpoint(endpoint)
            await client.get_messages(
                conversation_id=conversation_id,
                user_id=dify_user,
                limit=1,
            )
            return endpoint
        except dify_client_errors:
            continue
    return None


async def resolve_dify_user_for_conversation(
    db: AsyncSession,
    user: User,
    conversation_id: str,
    *,
    dify_user_hint: Optional[str] = None,
    server_hint: Optional[int] = None,
    mindbot_config_id_hint: Optional[int] = None,
) -> str:
    """Pick the Dify ``user`` string that owns ``conversation_id``."""
    targets = await build_user_dify_targets(db, user)
    if not targets:
        raise DifyConversationNotFoundError()

    if dify_user_hint:
        hint = dify_user_hint.strip()
        if hint:
            hinted = next((target for target in targets if target.dify_user == hint), None)
            if hinted is not None:
                endpoint = await _resolve_endpoint_for_conversation(
                    db,
                    hinted,
                    conversation_id,
                    hint,
                    server_hint=server_hint,
                    mindbot_config_id_hint=mindbot_config_id_hint,
                )
                if endpoint is not None:
                    return hint

    for target in _ordered_dify_targets(targets):
        endpoint = await _resolve_endpoint_for_conversation(
            db,
            target,
            conversation_id,
            target.dify_user,
            server_hint=server_hint if target.dify_user == (dify_user_hint or "").strip() else None,
            mindbot_config_id_hint=(
                mindbot_config_id_hint if target.dify_user == (dify_user_hint or "").strip() else None
            ),
        )
        if endpoint is not None:
            return target.dify_user

    raise DifyConversationNotFoundError(f"Conversation {conversation_id} not found for any bound Dify identity")


async def resolve_mindmate_stream_dify_user(
    db: AsyncSession,
    user: User,
    *,
    conversation_id: Optional[str],
    dify_user_hint: Optional[str] = None,
) -> str:
    """Dify ``user`` for a MindMate stream.

    New chats use the canonical id. Continuing a thread uses the hint when this
    account owns that key, then probes the account's other identities if the
    hint does not own the conversation. A key the account does not own is rejected.

    The history row's server is not passed in. With a server hint, endpoint
    resolution returns before ``get_messages`` runs, so a stale alias such as
    ``mg_user_<pk>`` would be sent for a thread that lives under the prefix.
    """
    canonical = mindmate_dify_user_id(user)
    conv = (conversation_id or "").strip()
    if not conv:
        return canonical

    targets = await build_user_dify_targets(db, user)
    allowed = {target.dify_user for target in targets}
    hint = (dify_user_hint or "").strip()
    if hint and hint not in allowed:
        raise MindmateStreamDifyUserRejected()

    return await resolve_dify_user_for_conversation(
        db,
        user,
        conv,
        dify_user_hint=hint or None,
    )


async def resolve_client_and_dify_user(
    db: AsyncSession,
    user: User,
    conversation_id: str,
    *,
    dify_user_hint: Optional[str] = None,
    server_hint: Optional[int] = None,
    mindbot_config_id_hint: Optional[int] = None,
) -> Tuple[AsyncDifyClient, str]:
    """Resolve Dify client + user key for one conversation operation."""
    targets = await build_user_dify_targets(db, user)
    dify_user = await resolve_dify_user_for_conversation(
        db,
        user,
        conversation_id,
        dify_user_hint=dify_user_hint,
        server_hint=server_hint,
        mindbot_config_id_hint=mindbot_config_id_hint,
    )
    chosen = next((target for target in targets if target.dify_user == dify_user), None)
    if chosen is None and targets:
        chosen = targets[0]
    if chosen is None:
        client = await resolve_mindmate_dify_client(
            db,
            getattr(user, "organization_id", None),
        )
        return client, dify_user

    endpoint = await _resolve_endpoint_for_conversation(
        db,
        chosen,
        conversation_id,
        dify_user,
        server_hint=server_hint,
        mindbot_config_id_hint=mindbot_config_id_hint,
    )
    if endpoint is not None:
        return _client_for_endpoint(endpoint), dify_user

    client = await resolve_mindmate_dify_client(
        db,
        getattr(user, "organization_id", None),
    )
    return client, dify_user


async def resolve_client_for_dify_user(
    db: AsyncSession,
    user: User,
    *,
    dify_user: str,
    server_hint: Optional[int] = None,
    mindbot_config_id_hint: Optional[int] = None,
) -> Tuple[AsyncDifyClient, str]:
    """Resolve Dify client for operations keyed by ``dify_user`` (e.g. message feedback)."""
    targets = await build_user_dify_targets(db, user)
    hint = (dify_user or "").strip()
    if not hint:
        client = await resolve_mindmate_dify_client(
            db,
            getattr(user, "organization_id", None),
        )
        return client, mindmate_dify_user_id(user)

    chosen = next((target for target in targets if target.dify_user == hint), None)
    if chosen is None:
        client = await resolve_mindmate_dify_client(
            db,
            getattr(user, "organization_id", None),
        )
        return client, hint

    org_id = int(chosen.organization_id)
    if org_id <= 0:
        client = await resolve_mindmate_dify_client(db, None)
        return client, hint

    org = await _load_org(db, org_id)
    if org is None:
        client = await resolve_mindmate_dify_client(db, org_id)
        return client, hint

    if server_hint is not None or mindbot_config_id_hint is not None:
        endpoint = await resolve_endpoint_for_message_fetch(
            db,
            org,
            channel=chosen.channel,
            server=int(server_hint or 1),
            mindbot_config_id=mindbot_config_id_hint,
            dify_user=hint,
            strict_org=False,
        )
        if endpoint is not None:
            return _client_for_endpoint(endpoint), hint

    org_by_id = {org_id: org}
    endpoints = await _endpoints_for_target(db, chosen, org_by_id)
    if endpoints:
        preferred = endpoints[0]
        if server_hint is not None:
            for endpoint in endpoints:
                if int(endpoint.server) == int(server_hint):
                    preferred = endpoint
                    break
        return _client_for_endpoint(preferred), hint

    client = await resolve_mindmate_dify_client(db, org_id)
    return client, hint
