"""LLM document rename requires the one-use library approval card.

`manage_documents action=rename` takes an explicit document id plus the new
title. The review and tool share the resolver so the card names the document
and new title that will actually be applied.
"""

import json
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from tests.helpers.import_state import clear_fake_database_modules

clear_fake_database_modules()

import core.database as cdb
import src.agent_tools.document_tools as dt
import src.agent_tools.library_tools as lt
from core.database import Document, Folder
from src.tool_approvals import (
    LIBRARY_FOLDER_APPROVAL_CATEGORY,
    tool_approval_store,
)
from src.tool_approval_scopes import ToolApprovalScope


@pytest.fixture(autouse=True)
def _bind(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    cdb.Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(lt, "SessionLocal", session_factory)
    monkeypatch.setattr(cdb, "SessionLocal", session_factory)
    yield


def _folder(name, owner="tester"):
    fid = str(uuid.uuid4())
    db = cdb.SessionLocal()
    try:
        db.add(Folder(id=fid, name=name, owner=owner, sort_order=0))
        db.commit()
        return fid
    finally:
        db.close()


def _doc(title="notes.md", owner="tester", folder_id=None, content="body"):
    doc_id = str(uuid.uuid4())
    db = cdb.SessionLocal()
    try:
        db.add(
            Document(
                id=doc_id,
                title=title,
                language="markdown",
                current_content=content,
                version_count=1,
                is_active=True,
                owner=owner,
                folder_id=folder_id,
            )
        )
        db.commit()
        return doc_id
    finally:
        db.close()


def _row(doc_id):
    db = cdb.SessionLocal()
    try:
        return db.query(Document).filter(Document.id == doc_id).first()
    finally:
        db.close()


def _review(args, owner="tester"):
    return lt.library_action_approval_review(
        "manage_documents", json.dumps(args), owner
    )


# ── tool behavior ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_rename_document_by_id():
    doc_id = _doc("notes.md")
    result = await dt.ManageDocumentTool().execute(
        json.dumps(
            {"action": "rename", "document_id": doc_id, "title": "renamed.md"}
        ),
        {"owner": "tester"},
    )
    assert result["exit_code"] == 0, result
    assert _row(doc_id).title == "renamed.md"
    assert result["document"]["title"] == "renamed.md"
    assert result["ui_event"] == "rename_document"
    assert result["doc_id"] == doc_id
    assert result["title"] == "renamed.md"


@pytest.mark.asyncio
async def test_rename_document_accepts_name_alias():
    doc_id = _doc("notes.md")
    result = await dt.ManageDocumentTool().execute(
        json.dumps(
            {"action": "rename", "document_id": doc_id, "name": "alias.md"}
        ),
        {"owner": "tester"},
    )
    assert result["exit_code"] == 0, result
    assert _row(doc_id).title == "alias.md"


@pytest.mark.asyncio
async def test_rename_document_requires_id_and_title():
    doc_id = _doc("notes.md")
    missing_id = await dt.ManageDocumentTool().execute(
        json.dumps({"action": "rename", "title": "x.md"}),
        {"owner": "tester"},
    )
    assert missing_id["exit_code"] == 1
    assert "document_id" in missing_id["error"]

    missing_title = await dt.ManageDocumentTool().execute(
        json.dumps({"action": "rename", "document_id": doc_id}),
        {"owner": "tester"},
    )
    assert missing_title["exit_code"] == 1
    assert "title" in missing_title["error"]

    empty_title = await dt.ManageDocumentTool().execute(
        json.dumps({"action": "rename", "document_id": doc_id, "title": "  "}),
        {"owner": "tester"},
    )
    assert empty_title["exit_code"] == 1
    assert "empty" in empty_title["error"]
    assert _row(doc_id).title == "notes.md"


@pytest.mark.asyncio
async def test_rename_document_owner_isolation():
    doc_id = _doc("notes.md", owner="alice")
    result = await dt.ManageDocumentTool().execute(
        json.dumps(
            {"action": "rename", "document_id": doc_id, "title": "hijack.md"}
        ),
        {"owner": "bob"},
    )
    assert result["exit_code"] == 1
    assert "not found" in result["error"]
    assert _row(doc_id).title == "notes.md"


# ── review card ────────────────────────────────────────────────────────────


def test_rename_review_names_old_and_new_title():
    work = _folder("Work")
    doc_id = _doc("Old.md", folder_id=work)
    review = _review(
        {"action": "rename", "document_id": doc_id, "title": "New.md"}
    )
    assert review is not None
    assert review["category"] == LIBRARY_FOLDER_APPROVAL_CATEGORY
    assert review["question"] == (
        'Do you want to rename "Old.md" (in "Work") to "New.md"?'
    )
    assert review["display_content"] == (
        'rename "Old.md" (in "Work") to "New.md"'
    )


def test_rename_review_skips_noop_and_invalid_requests():
    doc_id = _doc("Same.md")
    assert _review(
        {"action": "rename", "document_id": doc_id, "title": "Same.md"}
    ) is None
    assert _review({"action": "rename", "title": "New.md"}) is None
    assert _review(
        {"action": "rename", "document_id": "missing", "title": "New.md"}
    ) is None


# ── agent-loop approval ────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_agent_loop_pauses_before_renaming(monkeypatch):
    doc_id = _doc("Old.md")
    import src.agent_loop as agent_loop
    import src.tool_execution as tool_execution

    monkeypatch.setattr(tool_execution, "_owner_is_admin", lambda owner: True)
    monkeypatch.setattr(
        agent_loop, "get_setting", lambda key, default=None: default, raising=False
    )
    monkeypatch.setattr(agent_loop, "get_mcp_manager", lambda: None, raising=False)
    monkeypatch.setattr(agent_loop, "estimate_tokens", lambda *a, **k: 10)
    monkeypatch.setattr(
        agent_loop, "blocked_tools_for_owner", lambda owner: set(), raising=False
    )

    responses = [
        "```manage_documents\n"
        + json.dumps(
            {"action": "rename", "document_id": doc_id, "title": "New.md"}
        )
        + "\n```",
        "Done.",
    ]

    async def fake_stream(*args, **kwargs):
        yield "data: " + json.dumps({"delta": responses.pop(0)}) + "\n\n"
        yield "data: [DONE]\n\n"

    monkeypatch.setattr(agent_loop, "stream_llm_with_fallback", fake_stream)

    async def run(**kwargs):
        events = []
        async for chunk in agent_loop.stream_agent_loop(
            "http://local.test/v1",
            "small-local-model",
            [{"role": "user", "content": "rename that document"}],
            owner="tester",
            relevant_tools={"manage_documents", "list_library_files"},
            **kwargs,
        ):
            if chunk.startswith("data: ") and not chunk.startswith("data: [DONE]"):
                events.append(json.loads(chunk[6:]))
        return events

    first = await run(max_rounds=1)
    approval = next(
        event["ask_user"]
        for event in first
        if event.get("type") == "tool_output" and event.get("ask_user")
    )
    assert approval["question"] == 'Do you want to rename "Old.md" to "New.md"?'
    assert [opt["label"] for opt in approval["options"]] == ["Allow once", "Deny"]
    assert _row(doc_id).title == "Old.md"

    grant = tool_approval_store.consume(
        approval["approval_id"],
        decision="approve_task",
        owner="tester",
        session_id=None,
    )
    assert grant is not None
    assert grant.scope is ToolApprovalScope.SINGLE_ACTION
    assert grant.allow_remaining_actions is False

    approved_events = await run(max_rounds=1, exact_approval=grant)
    assert _row(doc_id).title == "New.md"
    assert any(
        event.get("type") == "ui_control"
        and (event.get("data") or {}).get("ui_event") == "rename_document"
        and (event.get("data") or {}).get("doc_id") == doc_id
        and (event.get("data") or {}).get("title") == "New.md"
        for event in approved_events
    ), approved_events


def test_rename_ui_event_updates_an_open_editor_tab():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    doc_js = (root / "static/js/document.js").read_text(encoding="utf-8")
    stream_js = (root / "static/js/chatStream.js").read_text(encoding="utf-8")

    assert "export function applyServerTitle" in doc_js
    assert "applyServerTitle," in doc_js
    assert "rename_document" in stream_js
    assert "documentModule.applyServerTitle" in stream_js
