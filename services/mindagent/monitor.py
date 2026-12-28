"""Content-free, cross-worker run timelines for the MindAgent operations panel."""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from time import monotonic
from typing import Literal

from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError

from models.domain.auth import User
from services.mindagent.models import Run, new_id, now
from services.mindagent.skills import Route
from services.mindagent.storage import session_scope

Node = Literal["coordinator", "memory", "retrieval", "teaching", "diagram"]
Status = Literal["running", "completed", "failed", "cancelled"]
logger = logging.getLogger(__name__)


@dataclass
class Timeline:
    """One small snapshot per state transition, not per text token."""

    user: User
    version: int
    run_id: str = field(default_factory=new_id)
    started_at: datetime = field(default_factory=now)
    events: list[dict] = field(default_factory=list)
    starts: dict[str, float] = field(default_factory=dict)
    status: Status = "running"

    async def record(
        self,
        node: Node,
        status: Status,
        *,
        count: int | None = None,
        tokens: tuple[int | None, int | None] = (None, None),
        route: Route | None = None,
    ) -> None:
        """Persist only fixed node labels, timing and counters, never provider payloads."""
        timestamp = monotonic()
        start = self.starts.setdefault(node, timestamp)
        self.events.append(
            {
                "seq": len(self.events) + 1,
                "node": node,
                "parent": None if node == "coordinator" else "coordinator",
                "status": status,
                "elapsed_ms": round((timestamp - start) * 1000),
                "input_tokens": tokens[0],
                "output_tokens": tokens[1],
                "count": count,
                **({"route": route.model_dump()} if route is not None else {}),
            }
        )
        if node == "coordinator":
            self.status = status
        try:
            async with asyncio.timeout(1):
                await self._save()
        except (OSError, SQLAlchemyError, RuntimeError) as exc:
            logger.warning("MindAgent telemetry unavailable (%s)", type(exc).__name__)

    async def _save(self) -> None:
        async with session_scope(self.user) as db:
            if len(self.events) == 1:
                await db.execute(
                    delete(Run).where(Run.user_id == self.user.id, Run.started_at < now() - timedelta(days=14))
                )
            await db.merge(
                Run(
                    id=self.run_id,
                    user_id=self.user.id,
                    started_at=self.started_at,
                    version=self.version,
                    status=self.status,
                    events=list(self.events),
                )
            )
            await db.commit()
