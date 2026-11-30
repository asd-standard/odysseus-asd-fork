"""Tests for the PzsWebVisualizer source endpoint.

``GET /api/document/{id}/pzs`` serves ``.pzs`` files verbatim and converts
``.board.md`` documents with the pure builder. These tests call the route
closure directly, matching the other document route tests.
"""

import tempfile
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from tests.helpers.import_state import clear_fake_database_modules

clear_fake_database_modules()

import core.database as cdb
import routes.document_routes as droutes
from core.database import Document

_TMPDB = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_ENGINE = create_engine(
    f"sqlite:///{_TMPDB.name}",
    connect_args={"check_same_thread": False},
    poolclass=NullPool,
)
cdb.Base.metadata.create_all(_ENGINE)
_TS = sessionmaker(bind=_ENGINE, autoflush=False, autocommit=False)


BOARD = """---
name: test-board.pzs
scene_zoom: 0
origin: 10, 20
---
# Title
Body text
"""

RAW_PZS = "0\t0\t0\nStringMediaObject\tstring:ffffff:Hello\t0\t10\t20\n"


def _req(user="alice"):
    return SimpleNamespace(state=SimpleNamespace(current_user=user))


def _endpoint(path):
    router = droutes.setup_document_routes(MagicMock(), None)
    for route in router.routes:
        if getattr(route, "path", None) == path and "GET" in getattr(route, "methods", set()):
            return route.endpoint
    raise RuntimeError(f"GET {path} not found")


def _bind_test_db():
    previous = droutes.SessionLocal
    droutes.SessionLocal = _TS
    return previous


def _seed_owner(owner="alice"):
    board_id = str(uuid.uuid4())
    pzs_id = str(uuid.uuid4())
    other_id = str(uuid.uuid4())
    db = _TS()
    try:
        db.add(
            Document(
                id=board_id,
                session_id=None,
                title="test-board.board.md",
                language="text",
                current_content=BOARD,
                version_count=1,
                is_active=True,
                owner=owner,
            )
        )
        db.add(
            Document(
                id=pzs_id,
                session_id=None,
                title="raw.pzs",
                language="text",
                current_content=RAW_PZS,
                version_count=1,
                is_active=True,
                owner=owner,
            )
        )
        db.add(
            Document(
                id=other_id,
                session_id=None,
                title="notes.md",
                language="markdown",
                current_content="# Notes",
                version_count=1,
                is_active=True,
                owner=owner,
            )
        )
        db.commit()
        return board_id, pzs_id, other_id
    finally:
        db.close()


@pytest.mark.asyncio
async def test_board_document_is_compiled_to_pzs():
    previous = _bind_test_db()
    try:
        endpoint = _endpoint("/api/document/{doc_id}/pzs")
        board_id, _pzs_id, _other_id = _seed_owner()

        response = await endpoint(_req("alice"), board_id)

        body = response.body.decode("utf-8")
        assert body.endswith("\n")
        assert body.splitlines()[0].startswith("0\t10\t20")
        assert "StringMediaObject\tstring:ffffff:Title" in body
        assert response.headers["cache-control"] == "no-store"
        assert "test-board.pzs" in response.headers["content-disposition"]
    finally:
        droutes.SessionLocal = previous


@pytest.mark.asyncio
async def test_pzs_document_is_served_verbatim():
    previous = _bind_test_db()
    try:
        endpoint = _endpoint("/api/document/{doc_id}/pzs")
        _board_id, pzs_id, _other_id = _seed_owner()

        response = await endpoint(_req("alice"), pzs_id)

        assert response.body.decode("utf-8") == RAW_PZS
        assert "raw.pzs" in response.headers["content-disposition"]
    finally:
        droutes.SessionLocal = previous


@pytest.mark.asyncio
async def test_other_document_types_are_rejected():
    previous = _bind_test_db()
    try:
        endpoint = _endpoint("/api/document/{doc_id}/pzs")
        _board_id, _pzs_id, other_id = _seed_owner()

        with pytest.raises(HTTPException) as exc:
            await endpoint(_req("alice"), other_id)

        assert exc.value.status_code == 400
    finally:
        droutes.SessionLocal = previous


@pytest.mark.asyncio
async def test_cross_owner_access_is_hidden():
    previous = _bind_test_db()
    try:
        endpoint = _endpoint("/api/document/{doc_id}/pzs")
        board_id, _pzs_id, _other_id = _seed_owner("bob")

        with pytest.raises(HTTPException) as exc:
            await endpoint(_req("alice"), board_id)

        assert exc.value.status_code == 404
    finally:
        droutes.SessionLocal = previous


@pytest.mark.asyncio
async def test_non_ascii_board_name_is_header_safe():
    previous = _bind_test_db()
    try:
        endpoint = _endpoint("/api/document/{doc_id}/pzs")
        board_id = str(uuid.uuid4())
        db = _TS()
        try:
            db.add(
                Document(
                    id=board_id,
                    session_id=None,
                    title="citta.board.md",
                    language="text",
                    current_content="---\nname: città.pzs\n---\n# Città\nTesto\n",
                    version_count=1,
                    is_active=True,
                    owner="alice",
                )
            )
            db.commit()
        finally:
            db.close()

        response = await endpoint(_req("alice"), board_id)

        disposition = response.headers["content-disposition"]
        assert disposition.endswith('.pzs"')
        assert "citt" in disposition
    finally:
        droutes.SessionLocal = previous


@pytest.mark.asyncio
async def test_blocking_overlap_is_rejected():
    previous = _bind_test_db()
    try:
        endpoint = _endpoint("/api/document/{doc_id}/pzs")
        board_id = str(uuid.uuid4())
        db = _TS()
        try:
            db.add(
                Document(
                    id=board_id,
                    session_id=None,
                    title="overlap.board.md",
                    language="text",
                    current_content="# Title {size=38}\nSubtitle {y=52 size=15}\n",
                    version_count=1,
                    is_active=True,
                    owner="alice",
                )
            )
            db.commit()
        finally:
            db.close()

        with pytest.raises(HTTPException) as exc:
            await endpoint(_req("alice"), board_id)

        assert exc.value.status_code == 422
        assert "overlapping text" in exc.value.detail
    finally:
        droutes.SessionLocal = previous
