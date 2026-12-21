"""
Shared Dify conversation-list mapping and endpoint helpers.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Optional, Tuple, Type

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from clients.dify import AsyncDifyClient
from clients.dify_exceptions import DifyAPIError
from models.domain.auth import Organization
from services.dify.export.endpoints import ExportDifyEndpoint, endpoints_for_target
from services.dify.export.transcript import ExportConversationSummary
from services.dify.export.types import UserTarget
from services.dify.org_mindmate_client import resolve_mindmate_dify_client
from utils.db.session_open import release_open_transaction, system_rls_session

DEFAULT_LIST_TIMEOUT = int(os.getenv("DIFY_TIMEOUT", "300"))
UNIFIED_LIST_MAX_PAGES = 20
UNIFIED_CATALOG_PAGE_SIZE = 100
UNIFIED_CATALOG_MAX_ROWS = UNIFIED_LIST_MAX_PAGES * UNIFIED_CATALOG_PAGE_SIZE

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


async def load_org(db: AsyncSession, org_id: int) -> Optional[Organization]:
    """Load an org across tenants without holding two pooled connections at once."""
    await release_open_transaction(db)
    async with system_rls_session() as system_db:
        result = await system_db.execute(select(Organization).where(Organization.id == org_id))
        return result.scalar_one_or_none()


def client_for_endpoint(endpoint: ExportDifyEndpoint) -> AsyncDifyClient:
    """Build a Dify client for one resolved list/export endpoint."""
    return AsyncDifyClient(
        api_key=endpoint.api_key,
        api_url=endpoint.api_url,
        timeout=DEFAULT_LIST_TIMEOUT,
    )


async def endpoints_for_list_target(
    db: AsyncSession,
    target: UserTarget,
    org_by_id: dict[int, Organization],
) -> List[ExportDifyEndpoint]:
    """Resolve Dify endpoints for one conversation-list identity."""
    org_id = int(target.organization_id)
    if org_id > 0:
        org = org_by_id.get(org_id)
        if org is None:
            org = await load_org(db, org_id)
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


def summary_from_dify_row(
    item: dict,
    target: UserTarget,
    endpoint: ExportDifyEndpoint,
) -> Optional[ExportConversationSummary]:
    """Map one Dify conversation payload onto an export summary row."""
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


def summary_dedupe_key(summary: ExportConversationSummary) -> str:
    """Stable merge key for one Dify conversation on one server and identity."""
    return f"{summary.server}:{summary.dify_user}:{summary.conversation_id}"


def summary_to_unified(summary: ExportConversationSummary) -> UnifiedConversation:
    """Convert an export summary into a history-list row."""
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
