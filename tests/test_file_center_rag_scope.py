"""Package-scoped RAG isolation tests for File Center.

Covers the pieces that keep diagram completion scoped to a package's documents
instead of the whole library:

* Package scope resolvers — keep published personal sources available during replacement.
* ``rag_context_state`` — suppresses implicit whole-library RAG.
* Keyword filter builders — translate a ``document_id`` *list* into a
  "match any of these docs" clause.
"""

from __future__ import annotations

from typing import cast
from unittest.mock import patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from services.knowledge import vibeflow_store
from services.knowledge.keyword_search_service import _append_document_id_clause
from services.knowledge.package_rag_scope import (
    PackageRagScope,
    personal_package_id_for_scope,
    resolve_diagram_rag_scope,
    resolve_package_rag_scope_by_id,
)
from services.llm.rag_context_state import is_implicit_rag_suppressed, suppress_implicit_rag


class _FakeResult:
    def __init__(self, scalar=None, scalars_list=None):
        self._scalar = scalar
        self._scalars_list = scalars_list or []

    def scalar_one_or_none(self):
        """Return the canned scalar value."""
        return self._scalar

    def __iter__(self):
        return iter(self._scalars_list)


class _FakeSession:
    """Async session stub that returns canned results in call order."""

    def __init__(self, results, source=None):
        self._results = list(results)
        self._source = source
        self.calls = 0

    async def execute(self, _stmt):
        """Return the next canned result for each execute call."""
        result = self._results[self.calls]
        self.calls += 1
        return result

    async def scalar(self, _statement):
        """Return the package source."""
        return self._source


@pytest.mark.asyncio
async def test_resolve_scope_none_without_package():
    """A diagram with no linked package resolves to None (whole-library decision deferred)."""
    session = _FakeSession([_FakeResult(scalar=None), _FakeResult(scalar=None)])
    scope = await resolve_diagram_rag_scope(cast(AsyncSession, session), user_id=1, diagram_id="d1")
    assert scope is None


@pytest.mark.asyncio
@pytest.mark.parametrize("source", [None, "doc_summary"])
async def test_resolve_scope_returns_completed_docs(source: str | None):
    """Non-personal packages still use only completed documents, even with OSS metadata."""
    session = _FakeSession(
        [
            _FakeResult(scalar=7),
            _FakeResult(
                scalars_list=[
                    (11, "completed", None, None),
                    (12, "completed", "rev", True),
                    (13, "failed", "old", True),
                ]
            ),
        ],
        source=source,
    )
    scope = await resolve_diagram_rag_scope(cast(AsyncSession, session), user_id=1, diagram_id="d1")
    assert scope is not None
    assert scope == PackageRagScope(
        package_id=7, source=source or "", document_ids=[11, 12], revisions={12: "rev"}, open_count=1
    )
    assert scope.has_corpus is True
    assert personal_package_id_for_scope(scope) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["knowledge_space", "canvas", "chrome_extension"])
@pytest.mark.parametrize("status", ["pending", "processing", "failed"])
async def test_replacement_keeps_published_manifests(source: str, status: str):
    """Both an immutable revision and a legacy publication still select their previous OSS keys."""
    session = _FakeSession(
        [_FakeResult(scalar=7), _FakeResult(scalars_list=[(11, status, "old", None), (12, status, None, True)])],
        source=source,
    )
    scope = await resolve_diagram_rag_scope(cast(AsyncSession, session), user_id=1, diagram_id="d1")
    assert scope is not None
    assert scope == PackageRagScope(package_id=7, source=source, document_ids=[11, 12], revisions={11: "old"})
    assert scope.has_corpus
    assert personal_package_id_for_scope(scope) == 7
    with patch.object(vibeflow_store, "read_object_text", return_value="[]") as read:
        vibeflow_store.load_package_manifest(1, scope)
    assert [call.args[0] for call in read.call_args_list] == [
        vibeflow_store.toc_object_key(1, 7, 11, "old"),
        vibeflow_store.toc_object_key(1, 7, 12),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["pending", "processing", "failed"])
async def test_unpublished_file_blocks_personal_folder(status: str):
    """A first upload blocks both generation and context retrieval, even alongside a published replacement."""
    session = _FakeSession(
        [
            _FakeResult(scalar=7),
            _FakeResult(
                scalars_list=[(11, "completed", None, None), (12, "failed", "old", True), (13, status, None, False)]
            ),
        ],
        source="canvas",
    )
    scope = await resolve_package_rag_scope_by_id(cast(AsyncSession, session), user_id=1, package_id=7)
    assert scope is not None
    assert scope == PackageRagScope(
        package_id=7, source="canvas", document_ids=[11, 12], revisions={12: "old"}, open_count=1
    )
    assert not scope.has_corpus
    assert personal_package_id_for_scope(scope) is None


def test_scope_empty_corpus_flag():
    """A package with no completed sources reports an empty corpus."""
    assert PackageRagScope(package_id=7, document_ids=[]).has_corpus is False


def test_suppress_implicit_rag_context():
    """The suppression flag is off by default and only set within the context."""
    assert is_implicit_rag_suppressed() is False
    with suppress_implicit_rag():
        assert is_implicit_rag_suppressed() is True
    assert is_implicit_rag_suppressed() is False


def test_keyword_clause_with_list():
    """A document_id list expands to an IN (...) clause with bound params."""
    params: dict = {}
    sql = _append_document_id_clause("SELECT 1 WHERE 1=1", params, [11, 12])
    assert "dc.document_id IN (:doc_id_0, :doc_id_1)" in sql
    assert params == {"doc_id_0": 11, "doc_id_1": 12}


def test_keyword_clause_with_single_id():
    """A single document_id expands to an equality clause."""
    params: dict = {}
    sql = _append_document_id_clause("SELECT 1 WHERE 1=1", params, 11)
    assert "dc.document_id = :document_id" in sql
    assert params == {"document_id": 11}


def test_personal_context_follows_a_finished_personal_folder():
    """A finished personal folder is used. An empty, busy, or document-summary folder is not."""
    empty = PackageRagScope(package_id=8, source="knowledge_space", document_ids=[])
    ready = PackageRagScope(package_id=8, source="knowledge_space", document_ids=[114])
    busy = PackageRagScope(package_id=8, source="knowledge_space", document_ids=[114], open_count=1)
    canvas = PackageRagScope(package_id=8, source="canvas", document_ids=[114])
    extension = PackageRagScope(package_id=8, source="chrome_extension", document_ids=[114])
    summary = PackageRagScope(package_id=8, source="doc_summary", document_ids=[114])
    assert personal_package_id_for_scope(None) is None
    assert personal_package_id_for_scope(empty) is None
    assert personal_package_id_for_scope(busy) is None
    assert personal_package_id_for_scope(summary) is None
    assert personal_package_id_for_scope(canvas) == 8
    assert personal_package_id_for_scope(extension) == 8
    assert personal_package_id_for_scope(ready) == 8


def test_keyword_clause_with_empty_list_is_noop():
    """An empty document_id list adds no clause (no accidental whole-library widening)."""
    params: dict = {}
    sql = _append_document_id_clause("SELECT 1 WHERE 1=1", params, [])
    assert sql == "SELECT 1 WHERE 1=1"
    assert not params
