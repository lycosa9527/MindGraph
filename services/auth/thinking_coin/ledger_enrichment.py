"""Resolve earn-task metadata for ledger API rows."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.thinking_coin import ThinkingCoinLedger
from services.auth.thinking_coin.task_registry import EarnTaskSnapshot, load_all_tasks


def collect_earn_task_ids(rows: list[ThinkingCoinLedger]) -> list[int]:
    """Collect unique earn-task ids referenced by ledger rows."""
    ids: list[int] = []
    seen: set[int] = set()
    for row in rows:
        if row.ref_type != "earn_task" or not row.ref_id:
            continue
        try:
            task_id = int(str(row.ref_id).strip())
        except ValueError:
            continue
        if task_id in seen:
            continue
        seen.add(task_id)
        ids.append(task_id)
    return ids


async def load_earn_tasks_by_ids(
    db: AsyncSession,
    task_ids: list[int],
) -> dict[int, EarnTaskSnapshot]:
    """Earn-task snapshots for ledger rows, from the process cache."""
    if not task_ids:
        return {}
    wanted = set(task_ids)
    tasks = await load_all_tasks(db)
    return {task.id: task for task in tasks if task.id in wanted}
