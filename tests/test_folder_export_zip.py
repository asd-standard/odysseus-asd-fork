"""Recursive Library folder download (``/api/documents/export-folder-zip``).

The folder zip must preserve the selected folder as the archive root, include
every descendant folder (even empty ones), skip archived/inactive/other-owner
documents, sanitize names, and enforce the in-memory zip guard.
"""

import io
import tempfile
import uuid
import zipfile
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
import routes.document.document_routes as droutes
from core.database import Document, Folder

_TMPDB = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_ENGINE = create_engine(
    f"sqlite:///{_TMPDB.name}",
    connect_args={"check_same_thread": False},
    poolclass=NullPool,
)
cdb.Base.metadata.create_all(_ENGINE)
_TS = sessionmaker(bind=_ENGINE, autoflush=False, autocommit=False)


@pytest.fixture(autouse=True)
def _bind_test_db(monkeypatch):
    monkeypatch.setattr(droutes, "SessionLocal", _TS)
    yield


class _Req:
    def __init__(self, user="tester", body=None):
        self.state = SimpleNamespace(current_user=user)
        self._body = body or {}

    async def json(self):
        return self._body


def _endpoint():
    router = droutes.setup_document_routes(MagicMock(), None)
    for route in router.routes:
        if (
            getattr(route, "path", None) == "/api/documents/export-folder-zip"
            and "POST" in getattr(route, "methods", set())
        ):
            return route.endpoint
    raise RuntimeError("export-folder-zip endpoint not found")


def _folder(name, parent_id=None, owner="tester"):
    fid = str(uuid.uuid4())
    db = _TS()
    try:
        db.add(Folder(id=fid, name=name, parent_id=parent_id, owner=owner, sort_order=0))
        db.commit()
        return fid
    finally:
        db.close()


def _doc(
    title,
    folder_id,
    *,
    content="body",
    language="markdown",
    owner="tester",
    archived=False,
    is_active=True,
):
    did = str(uuid.uuid4())
    db = _TS()
    try:
        db.add(Document(
            id=did,
            title=title,
            language=language,
            current_content=content,
            version_count=1,
            is_active=is_active,
            archived=archived,
            owner=owner,
            folder_id=folder_id,
        ))
        db.commit()
        return did
    finally:
        db.close()


async def _download(folder_id, user="tester"):
    endpoint = _endpoint()
    return await endpoint(_Req(user, {"folder_id": folder_id}))


def _zip_names(response) -> set[str]:
    with zipfile.ZipFile(io.BytesIO(response.body)) as zf:
        return set(zf.namelist())


@pytest.mark.asyncio
async def test_folder_zip_is_recursive_and_keeps_empty_dirs():
    root = _folder("Work")
    reports = _folder("Reports", root)
    empty = _folder("Empty", reports)
    year = _folder("2026", reports)
    sibling = _folder("Sibling")

    _doc("notes", root, content="root")
    _doc("q1", reports)
    _doc("summary", year)
    _doc("outside", sibling)
    _doc("archived", root, archived=True)
    _doc("inactive", root, is_active=False)

    response = await _download(root)
    assert response.media_type == "application/zip"
    names = _zip_names(response)

    assert "Work/" in names
    assert "Work/Reports/" in names
    assert "Work/Reports/Empty/" in names
    assert "Work/Reports/2026/" in names
    assert "Work/notes.md" in names
    assert "Work/Reports/q1.md" in names
    assert "Work/Reports/2026/summary.md" in names
    assert not any("outside" in n for n in names)
    assert not any("archived" in n for n in names)
    assert not any("inactive" in n for n in names)
    assert not any("Sibling" in n for n in names)


@pytest.mark.asyncio
async def test_empty_folder_still_produces_its_root_directory():
    root = _folder("Empty root")
    response = await _download(root)
    assert _zip_names(response) == {"Empty root/"}


@pytest.mark.asyncio
async def test_duplicate_document_names_get_suffixes():
    root = _folder("Docs")
    _doc("same", root)
    _doc("same", root)
    names = _zip_names(await _download(root))
    assert "Docs/same.md" in names
    assert "Docs/same-1.md" in names


@pytest.mark.asyncio
async def test_other_owners_folder_is_not_found():
    other = _folder("Private", owner="alice")
    with pytest.raises(HTTPException) as exc:
        await _download(other, user="tester")
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_other_owners_documents_are_excluded():
    root = _folder("Shared")
    _doc("mine", root, owner="tester")
    _doc("theirs", root, owner="alice")
    names = _zip_names(await _download(root, user="tester"))
    assert "Shared/mine.md" in names
    assert not any("theirs" in n for n in names)


@pytest.mark.asyncio
async def test_folder_zip_document_cap(monkeypatch):
    root = _folder("Large")
    _doc("one", root)
    _doc("two", root)
    monkeypatch.setattr(droutes, "MAX_FOLDER_ZIP_DOCS", 1)
    with pytest.raises(HTTPException) as exc:
        await _download(root)
    assert exc.value.status_code == 413
    assert "too large" in exc.value.detail.lower()
