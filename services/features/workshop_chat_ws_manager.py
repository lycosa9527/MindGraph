"""
Workshop Chat WebSocket Manager
================================

Connection registry, channel subscriptions, and real-time broadcast
for the workshop chat system.

Each user may have multiple WebSockets (one per tab). The manager tracks
which channels each socket is subscribed to and unions them for fan-out.

For multi-worker scaling, Redis Pub/Sub can be layered on top.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import asyncio
import json
import logging
import time
from typing import Any, Dict, Iterable, List, Optional, Set

from fastapi import WebSocket
from fastapi.websockets import WebSocketState

from services.features import workshop_chat_presence_store
from services.features.workshop_chat_presence_store import PRESENCE_SOURCE_WORKSHOP
from services.features.ws_redis_fanout_config import is_ws_fanout_enabled
from services.features.ws_redis_fanout_safe import publish_chat_fanout_or_defer
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from utils.ws_limits import WS_PUSH_SEND_ERRORS


def _dumps(obj: Any) -> str:
    """Serialize a dict to a JSON string."""
    return json.dumps(obj, ensure_ascii=False)


logger = logging.getLogger(__name__)
_OUTAGE_KEY = "workshop.chat_fanout"
TYPING_EXPIRE_SECONDS = 5


async def _publish_chat_or_defer(envelope: Dict[str, Any]) -> bool:
    """Publish chat fan-out. Redis connect failures stay inside this worker."""
    return await publish_chat_fanout_or_defer(
        envelope,
        logger=logger,
        outage_key=_OUTAGE_KEY,
        deferred_message="[WorkshopChat] fan-out deferred; Redis unreachable",
        failed_message="[WorkshopChat] fan-out publish failed: %s",
        recovered_message="[WorkshopChat] fan-out recovered",
    )


class _UserConnection:
    """Tracks a single user's WebSocket state."""

    __slots__ = (
        "websocket",
        "user_id",
        "username",
        "avatar",
        "subscribed_channels",
        "presence_org_id",
        "extra_presence_org_ids",
    )

    def __init__(
        self,
        websocket: WebSocket,
        user_id: int,
        username: str,
        avatar: Optional[str],
    ):
        """init  ."""
        self.websocket = websocket
        self.user_id = user_id
        self.username = username
        self.avatar = avatar
        self.subscribed_channels: Set[int] = set()
        self.presence_org_id: Optional[int] = None
        self.extra_presence_org_ids: Set[int] = set()


class ChatConnectionManager:
    """Manages WebSocket connections for workshop chat."""

    def __init__(self):
        """init  ."""
        self._connections: Dict[int, List[_UserConnection]] = {}
        self._channel_subscribers: Dict[int, Set[int]] = {}
        self._typing_state: Dict[str, float] = {}

    def _conns(self, user_id: int) -> List[_UserConnection]:
        """Sockets currently registered for this user."""
        return self._connections.get(user_id, [])

    def _iter_all_conns(self) -> Iterable[tuple[int, _UserConnection]]:
        """Yield ``(user_id, connection)`` for every live socket."""
        for uid, conns in self._connections.items():
            for conn in conns:
                yield uid, conn

    def subscribed_channel_ids(self, user_id: int) -> Set[int]:
        """Channel ids this user's open sockets are listening to."""
        return self._union_subscribed_channels(user_id)

    def retain_channel_subscriptions(self, user_id: int, allowed: Set[int]) -> None:
        """Drop channel listeners the user can no longer read."""
        for conn in self._conns(user_id):
            conn.subscribed_channels &= allowed
        self._rebuild_channel_subscribers(user_id)

    def _union_subscribed_channels(self, user_id: int) -> Set[int]:
        """Union of channel subscriptions across this user's sockets."""
        union: Set[int] = set()
        for conn in self._conns(user_id):
            union |= conn.subscribed_channels
        return union

    def _rebuild_channel_subscribers(self, user_id: int) -> None:
        """Refresh ``_channel_subscribers`` from the user's remaining sockets."""
        for ch_id, subs in list(self._channel_subscribers.items()):
            subs.discard(user_id)
            if not subs:
                del self._channel_subscribers[ch_id]
        for ch_id in self._union_subscribed_channels(user_id):
            self._channel_subscribers.setdefault(ch_id, set()).add(user_id)

    @property
    def online_user_ids(self) -> Set[int]:
        """Set of currently connected user IDs."""
        return set(self._connections.keys())

    async def connect(
        self,
        websocket: WebSocket,
        user_id: int,
        username: str,
        avatar: Optional[str] = None,
    ) -> None:
        """Register a WebSocket without dropping other tabs for the same user."""
        conn = _UserConnection(
            websocket,
            user_id,
            username,
            avatar,
        )
        self._connections.setdefault(user_id, []).append(conn)
        logger.info("[ChatWS] User %d (%s) connected", user_id, username)

    async def disconnect(
        self,
        user_id: int,
        websocket: Optional[WebSocket] = None,
    ) -> tuple[Set[int], Optional[int]]:
        """Remove one socket (or all) and rebuild subscriptions.

        Returns subscribed channel IDs and presence org only when the last
        socket for this user is gone (for offline broadcast).
        """
        conns = self._conns(user_id)
        if not conns:
            return set(), None

        if websocket is None:
            removed = list(conns)
            remaining: List[_UserConnection] = []
        else:
            remaining = [conn for conn in conns if conn.websocket is not websocket]
            removed = [conn for conn in conns if conn.websocket is websocket]

        if remaining:
            self._connections[user_id] = remaining
            self._rebuild_channel_subscribers(user_id)
            logger.info("[ChatWS] User %d closed a tab (%d remain)", user_id, len(remaining))
            return set(), None

        subscribed = set()
        for conn in removed:
            subscribed |= conn.subscribed_channels
        presence_orgs: Set[int] = set()
        for conn in removed:
            if conn.presence_org_id is not None:
                presence_orgs.add(conn.presence_org_id)
            presence_orgs.update(conn.extra_presence_org_ids)
        presence_org = next((conn.presence_org_id for conn in removed if conn.presence_org_id), None)
        still_online: Set[int] = set()
        for org_id in presence_orgs:
            try:
                if await workshop_chat_presence_store.remove_presence_org_user(
                    org_id,
                    user_id,
                    source=PRESENCE_SOURCE_WORKSHOP,
                ):
                    still_online.add(org_id)
            except BACKGROUND_INFRA_ERRORS as exc:
                logger.debug("Presence org user removal failed: %s", exc)
        self._connections.pop(user_id, None)
        self._rebuild_channel_subscribers(user_id)
        logger.info("[ChatWS] User %d disconnected", user_id)
        for org_id in presence_orgs:
            if org_id == presence_org or org_id in still_online:
                continue
            await self.broadcast_org_presence(
                user_id,
                "offline",
                org_id,
                exclude_user=user_id,
            )
        if presence_org in still_online:
            presence_org = None
        return subscribed, presence_org

    async def set_presence_org(self, user_id: int, org_id: int) -> None:
        """Scope workshop presence (contacts sidebar) to this organization."""
        await self.set_presence_orgs(user_id, [org_id])

    def _presence_org_ids(self, user_id: int) -> Set[int]:
        """Schools this user's sockets currently mark them online in."""
        org_ids: Set[int] = set()
        for conn in self._conns(user_id):
            if conn.presence_org_id is not None:
                org_ids.add(conn.presence_org_id)
            org_ids.update(conn.extra_presence_org_ids)
        return org_ids

    async def set_presence_orgs(self, user_id: int, org_ids: list[int]) -> None:
        """Mark the user online in each bound school and drop schools they left."""
        if not org_ids:
            return
        previous = self._presence_org_ids(user_id)
        primary = int(org_ids[0])
        extras = {int(org_id) for org_id in org_ids[1:]}
        for conn in self._conns(user_id):
            conn.presence_org_id = primary
            conn.extra_presence_org_ids = set(extras)
        for org_id in org_ids:
            try:
                await workshop_chat_presence_store.touch_presence_org_user(
                    int(org_id),
                    user_id,
                    source=PRESENCE_SOURCE_WORKSHOP,
                )
            except BACKGROUND_INFRA_ERRORS as exc:
                logger.debug("Presence org user touch failed: %s", exc)
        for org_id in previous - {primary, *extras}:
            try:
                still_online = await workshop_chat_presence_store.remove_presence_org_user(
                    org_id,
                    user_id,
                    source=PRESENCE_SOURCE_WORKSHOP,
                )
            except BACKGROUND_INFRA_ERRORS as exc:
                logger.debug("Presence org user removal failed: %s", exc)
                still_online = False
            if still_online:
                continue
            await self.broadcast_org_presence(
                user_id,
                "offline",
                org_id,
                exclude_user=user_id,
            )

    async def replace_presence_orgs(self, user_id: int, org_ids: list[int]) -> None:
        """Move a connected user onto exactly these schools."""
        if not self._conns(user_id):
            return
        previous = self._presence_org_ids(user_id)
        desired = [int(org_id) for org_id in org_ids if int(org_id) > 0]
        if not desired:
            for conn in self._conns(user_id):
                conn.presence_org_id = None
                conn.extra_presence_org_ids = set()
            for org_id in previous:
                try:
                    still_online = await workshop_chat_presence_store.remove_presence_org_user(
                        org_id,
                        user_id,
                        source=PRESENCE_SOURCE_WORKSHOP,
                    )
                except BACKGROUND_INFRA_ERRORS as exc:
                    logger.debug("Presence org user removal failed: %s", exc)
                    still_online = False
                if still_online:
                    continue
                await self.broadcast_org_presence(
                    user_id,
                    "offline",
                    org_id,
                    exclude_user=user_id,
                )
            return
        await self.set_presence_orgs(user_id, desired)
        for org_id in set(desired) - previous:
            await self.broadcast_org_presence(
                user_id,
                "active",
                org_id,
                exclude_user=user_id,
            )

    def get_presence_org_id(self, user_id: int) -> Optional[int]:
        """Organization ID used for org-wide presence, if subscribed."""
        for conn in self._conns(user_id):
            if conn.presence_org_id is not None:
                return conn.presence_org_id
        return None

    async def touch_presence_heartbeat(self, user_id: int) -> None:
        """Refresh Redis org presence TTL so a quiet socket stays online."""
        org_ids: Set[int] = set()
        for conn in self._conns(user_id):
            if conn.presence_org_id is not None:
                org_ids.add(conn.presence_org_id)
            org_ids.update(conn.extra_presence_org_ids)
        if not org_ids:
            return
        try:
            for org_id in org_ids:
                await workshop_chat_presence_store.touch_presence_org_user(
                    org_id,
                    user_id,
                    source=PRESENCE_SOURCE_WORKSHOP,
                )
        except BACKGROUND_INFRA_ERRORS as exc:
            logger.debug("Presence heartbeat refresh failed: %s", exc)

    async def presence_org_online_ids(self, org_id: int) -> Set[int]:
        """User IDs with an active WS and the same presence org scope."""
        if is_ws_fanout_enabled():
            try:
                return await workshop_chat_presence_store.online_user_ids_for_org(
                    org_id,
                )
            except BACKGROUND_INFRA_ERRORS as exc:
                logger.debug("Presence org online users lookup failed: %s", exc)
        return {
            uid
            for uid, conn in self._iter_all_conns()
            if conn.presence_org_id == org_id or org_id in conn.extra_presence_org_ids
        }

    async def broadcast_org_presence(
        self,
        user_id: int,
        status: str,
        org_id: int,
        exclude_user: Optional[int] = None,
    ) -> None:
        """Notify everyone in the same presence org (workshop contacts list)."""
        payload = _dumps(
            {
                "type": "presence",
                "user_id": user_id,
                "status": status,
            }
        )
        if is_ws_fanout_enabled():
            await _publish_chat_or_defer(
                {
                    "v": 1,
                    "k": "po",
                    "oid": org_id,
                    "ex": exclude_user,
                    "d": payload,
                }
            )
            return
        tasks = []
        for uid, conn in self._iter_all_conns():
            if exclude_user is not None and uid == exclude_user:
                continue
            if conn.presence_org_id != org_id and org_id not in conn.extra_presence_org_ids:
                continue
            tasks.append(self._safe_send(conn.websocket, payload, uid))
        if tasks:
            await asyncio.gather(*tasks)

    def subscribe_channels(
        self,
        user_id: int,
        channel_ids: list,
        websocket: Optional[WebSocket] = None,
    ) -> None:
        """Subscribe one socket (or the latest) to a set of channels."""
        conns = self._conns(user_id)
        if not conns:
            return
        target = None
        if websocket is not None:
            target = next((conn for conn in conns if conn.websocket is websocket), None)
        if target is None:
            target = conns[-1]
        target.subscribed_channels = set(channel_ids)
        self._rebuild_channel_subscribers(user_id)

    def is_user_subscribed_to_channel(
        self,
        user_id: int,
        channel_id: int,
    ) -> bool:
        """Return True if any of the user's sockets is subscribed to the channel."""
        return channel_id in self._union_subscribed_channels(user_id)

    async def broadcast_to_channel(
        self,
        channel_id: int,
        payload: Dict[str, Any],
        exclude_user: Optional[int] = None,
    ) -> None:
        """Send a message to all subscribers of a channel."""
        data = _dumps(payload)
        if is_ws_fanout_enabled():
            await _publish_chat_or_defer(
                {
                    "v": 1,
                    "k": "ch",
                    "cid": channel_id,
                    "ex": exclude_user,
                    "d": data,
                }
            )
            return
        subscriber_ids = self._channel_subscribers.get(channel_id, set()).copy()
        if exclude_user:
            subscriber_ids.discard(exclude_user)

        tasks = []
        for uid in subscriber_ids:
            for conn in self._conns(uid):
                if channel_id in conn.subscribed_channels:
                    tasks.append(self._safe_send(conn.websocket, data, uid))
        if tasks:
            await asyncio.gather(*tasks)

    async def send_to_user(
        self,
        user_id: int,
        payload: Dict[str, Any],
    ) -> bool:
        """Send a message to a specific user if online."""
        data = _dumps(payload)
        if is_ws_fanout_enabled():
            await _publish_chat_or_defer(
                {
                    "v": 1,
                    "k": "u",
                    "uid": user_id,
                    "d": data,
                }
            )
            return True
        conns = self._conns(user_id)
        if not conns:
            return False
        results = await asyncio.gather(*[self._safe_send(conn.websocket, data, user_id) for conn in conns])
        return any(results)

    async def broadcast_typing_channel(
        self,
        channel_id: int,
        user_id: int,
        username: str,
        topic_id: Optional[int] = None,
    ) -> None:
        """Broadcast typing indicator for a channel or topic."""
        self.cleanup_typing_state()
        key = f"ch:{channel_id}:t:{topic_id}:u:{user_id}"
        now = time.time()
        if now - self._typing_state.get(key, 0) < 2:
            return
        self._typing_state[key] = now

        msg_type = "typing_topic" if topic_id else "typing_channel"
        payload: Dict[str, Any] = {
            "type": msg_type,
            "channel_id": channel_id,
            "user_id": user_id,
            "username": username,
        }
        if topic_id:
            payload["topic_id"] = topic_id
        await self.broadcast_to_channel(
            channel_id,
            payload,
            exclude_user=user_id,
        )

    async def broadcast_typing_dm(
        self,
        sender_id: int,
        recipient_id: int,
        username: str,
    ) -> None:
        """Broadcast typing indicator for a DM conversation."""
        self.cleanup_typing_state()
        key = f"dm:{sender_id}:{recipient_id}"
        now = time.time()
        if now - self._typing_state.get(key, 0) < 2:
            return
        self._typing_state[key] = now

        await self.send_to_user(
            recipient_id,
            {
                "type": "typing_dm",
                "sender_id": sender_id,
                "username": username,
            },
        )

    async def broadcast_presence(
        self,
        user_id: int,
        status: str,
        channel_ids: Optional[Set[int]] = None,
    ) -> None:
        """Broadcast presence change to channels the user is in.

        If *channel_ids* is supplied (e.g. from disconnect), those are used
        instead of reading from the live connection (which may already be
        removed).
        """
        if channel_ids is None:
            channel_ids = self._union_subscribed_channels(user_id)
        payload = {"type": "presence", "user_id": user_id, "status": status}
        for ch_id in channel_ids:
            await self.broadcast_to_channel(ch_id, payload, exclude_user=user_id)

    def cleanup_typing_state(self) -> None:
        """Remove expired typing indicators."""
        now = time.time()
        expired = [k for k, v in self._typing_state.items() if now - v > TYPING_EXPIRE_SECONDS]
        for key in expired:
            del self._typing_state[key]

    @staticmethod
    async def _safe_send(websocket: WebSocket, data: str, user_id: int) -> bool:
        """Send data to a WebSocket, handling connection errors."""
        try:
            if websocket.client_state == WebSocketState.CONNECTED:
                await websocket.send_text(data)
                return True
        except WS_PUSH_SEND_ERRORS:
            logger.debug("[ChatWS] Failed to send to user %d", user_id)
        return False

    async def deliver_local_channel_broadcast(
        self,
        channel_id: int,
        exclude_user: Optional[int],
        data: str,
    ) -> None:
        """Deliver a channel payload to local subscribers (Redis fan-out path)."""
        subscriber_ids = self._channel_subscribers.get(channel_id, set()).copy()
        if exclude_user is not None:
            subscriber_ids.discard(exclude_user)
        tasks = []
        for uid in subscriber_ids:
            for conn in self._conns(uid):
                if channel_id in conn.subscribed_channels:
                    tasks.append(self._safe_send(conn.websocket, data, uid))
        if tasks:
            await asyncio.gather(*tasks)

    async def deliver_local_user_message(self, user_id: int, data: str) -> None:
        """Deliver a user-targeted payload on this worker only."""
        conns = self._conns(user_id)
        if not conns:
            return
        await asyncio.gather(*[self._safe_send(conn.websocket, data, user_id) for conn in conns])

    async def deliver_local_presence_org(
        self,
        org_id: int,
        exclude_user: Optional[int],
        data: str,
    ) -> None:
        """Deliver presence org payload to local connections scoped to org."""
        tasks = []
        for uid, conn in self._iter_all_conns():
            if exclude_user is not None and uid == exclude_user:
                continue
            if conn.presence_org_id != org_id and org_id not in conn.extra_presence_org_ids:
                continue
            tasks.append(self._safe_send(conn.websocket, data, uid))
        if tasks:
            await asyncio.gather(*tasks)


chat_ws_manager = ChatConnectionManager()
