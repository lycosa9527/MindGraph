"""
Deferred foreign keys for PG merge cycles.

Some rows must insert before the table their nullable FK points at
(document_batches.diagram_id vs diagrams.knowledge_package_id). The FK
value is cleared on insert, then written back once the parent table
has been merged. Parents that never land stay NULL.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import text
from sqlalchemy.engine import Engine

from services.admin.pg_merge_config import TABLE_MERGE_CONFIG
from services.utils.error_types import DATABASE_ERRORS

logger = logging.getLogger(__name__)

HeldFk = Tuple[str, Any]


def apply_self_ref_updates(
    live_engine: Engine,
    table_name: str,
    pk_col: str,
    self_ref_col: str,
    updates: List[Tuple[Any, Any]],
    table_id_map: Dict[Any, Any],
) -> None:
    """Resolve self-referencing FK columns after all rows are inserted."""
    resolved: List[Dict[str, Any]] = []
    for new_pk, old_ref_val in updates:
        new_ref_val = table_id_map.get(old_ref_val)
        if new_ref_val is not None:
            resolved.append({"ref": new_ref_val, "pk": new_pk})

    if not resolved:
        return

    update_sql = text(f'UPDATE "{table_name}" SET "{self_ref_col}" = :ref WHERE "{pk_col}" = :pk')
    applied = 0
    with live_engine.connect() as conn:
        txn = conn.begin()
        try:
            for params in resolved:
                savepoint = conn.begin_nested()
                try:
                    conn.execute(update_sql, params)
                    savepoint.commit()
                    applied += 1
                except DATABASE_ERRORS as exc:
                    savepoint.rollback()
                    logger.debug(
                        "[PGMerge] Self-ref update failed for %s pk=%s: %s",
                        table_name,
                        params["pk"],
                        exc,
                    )
            txn.commit()
        except DATABASE_ERRORS:
            txn.rollback()
            raise

    if applied:
        logger.info(
            "[PGMerge] %s: applied %d self-ref updates for %s",
            table_name,
            applied,
            self_ref_col,
        )


def load_live_pk_sets(
    live_engine: Engine,
    deferred_fk_remaps: Dict[str, str],
) -> Dict[str, Set[Any]]:
    """Primary keys already on live for each deferred FK target table."""
    pk_sets: Dict[str, Set[Any]] = {}
    for source_table in set(deferred_fk_remaps.values()):
        pk_col = TABLE_MERGE_CONFIG.get(source_table, {}).get("pk_column", "id")
        try:
            with live_engine.connect() as conn:
                rows = conn.execute(text(f'SELECT "{pk_col}" FROM "{source_table}"'))
                pk_sets[source_table] = {row[0] for row in rows}
        except DATABASE_ERRORS as exc:
            logger.debug(
                "[PGMerge] Live PK lookup skipped for %s: %s",
                source_table,
                exc,
            )
            pk_sets[source_table] = set()
    return pk_sets


def peel_deferred_fks(
    values: Dict[str, Any],
    deferred_fk_remaps: Dict[str, str],
    id_maps: Dict[str, Dict],
    live_pk_sets: Dict[str, Set[Any]],
) -> Dict[str, HeldFk]:
    """Keep FKs that already resolve; null the rest and return them to fill later."""
    held: Dict[str, HeldFk] = {}
    for column, source_table in deferred_fk_remaps.items():
        old_value = values.get(column)
        if old_value is None:
            continue
        mapped = id_maps.get(source_table, {}).get(old_value)
        if mapped is not None:
            values[column] = mapped
            continue
        # UUID / string primary keys keep their value across databases.
        # Serial ids do not: a live row with the same integer is a different record.
        pk_type = TABLE_MERGE_CONFIG.get(source_table, {}).get("pk_type", "serial")
        if pk_type in ("uuid", "string_pk") and old_value in live_pk_sets.get(source_table, set()):
            continue
        values[column] = None
        held[column] = (source_table, old_value)
    return held


def deferred_fk_rows(
    table_name: str,
    pk_col: str,
    new_pk: Any,
    held: Optional[Dict[str, HeldFk]],
) -> List[Dict[str, Any]]:
    """Rows to fill after the parent table merges. Empty when nothing was peeled."""
    if not held or new_pk is None:
        return []
    return [
        {
            "table": table_name,
            "pk_col": pk_col,
            "pk": new_pk,
            "column": column,
            "source_table": source_table,
            "old_value": old_value,
        }
        for column, (source_table, old_value) in held.items()
    ]


def apply_deferred_fk_updates(
    live_engine: Engine,
    ready: List[Dict[str, Any]],
    id_maps: Dict[str, Dict],
) -> int:
    """Write deferred FK values that now exist in id_maps. Return how many landed."""
    applied = 0
    with live_engine.connect() as conn:
        txn = conn.begin()
        try:
            for item in ready:
                new_value = id_maps.get(item["source_table"], {}).get(item["old_value"])
                if new_value is None:
                    continue
                sql = text(
                    f'UPDATE "{item["table"]}" SET "{item["column"]}" = :val '
                    f'WHERE "{item["pk_col"]}" = :pk AND "{item["column"]}" IS NULL'
                )
                savepoint = conn.begin_nested()
                try:
                    conn.execute(sql, {"val": new_value, "pk": item["pk"]})
                    savepoint.commit()
                    applied += 1
                except DATABASE_ERRORS as exc:
                    savepoint.rollback()
                    logger.debug(
                        "[PGMerge] Deferred FK update failed %s pk=%s: %s",
                        item["table"],
                        item["pk"],
                        exc,
                    )
            txn.commit()
        except DATABASE_ERRORS:
            txn.rollback()
            raise
    if ready:
        logger.info(
            "[PGMerge] Deferred FK fill: applied=%d left_null=%d",
            applied,
            len(ready) - applied,
        )
    return applied


def flush_deferred_for_table(
    live_engine: Engine,
    pending: List[Dict[str, Any]],
    id_maps: Dict[str, Dict],
    source_table: str,
) -> None:
    """Fill deferred FKs whose parent table just finished merging."""
    ready = [item for item in pending if item["source_table"] == source_table]
    if not ready:
        return
    pending[:] = [item for item in pending if item["source_table"] != source_table]
    apply_deferred_fk_updates(live_engine, ready, id_maps)
