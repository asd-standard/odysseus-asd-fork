"""LLM document delete/tidy must require a one-use human approval card.

The reported bug: `manage_documents action=delete` in a trusted run skipped the
library approval review (it only covered move), so deletion went through the
external-context gate only — which is disarmed when no untrusted context was
seen. These tests pin the new id-only delete resolver and the delete/tidy
review cards.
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
                deleted_at=None,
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


def _review(args, owner="tester", ctx=None):
    return lt.library_action_approval_review(
        "manage_documents", json.dumps(args), owner, ctx=ctx
    )


# ── review cards ───────────────────────────────────────────────────────────


def test_delete_review_names_document_and_folder():
    work = _folder("Work")
    doc_id = _doc("Legenda.md", folder_id=work)
    review = _review({"action": "delete", "document_id": doc_id})
    assert review is not None
    assert review["category"] == LIBRARY_FOLDER_APPROVAL_CATEGORY
    assert review["question"] == (
        'Do you want to move "Legenda.md" (in "Work") to Trash?'
    )
    assert review["display_content"] == (
        'move "Legenda.md" (in "Work") to Trash'
    )
    assert "Trash" in review["description"]


def test_delete_review_without_id_or_target_returns_none():
    assert _review({"action": "delete"}) is None
    assert _review({"action": "delete", "document_id": "missing"}) is None


def test_delete_review_skips_the_open_editor_document():
    doc_id = _doc("Open.md")
    dt.set_active_document(doc_id)
    try:
        review = _review(
            {"action": "delete", "document_id": doc_id},
            ctx={"editor_open": True},
        )
        assert review is None
    finally:
        dt.set_active_document(None)


def test_tidy_review_always_requires_approval():
    review = _review({"action": "tidy"})
    assert review is not None
    assert review["category"] == LIBRARY_FOLDER_APPROVAL_CATEGORY
    assert "tidy the library" in review["question"]
    assert "Trash" in review["question"]
    assert "tidy the library" in review["display_content"]


# ── tool behavior ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_delete_without_id_is_rejected_and_deletes_nothing():
    doc_id = _doc("Open.md")
    dt.set_active_document(doc_id)
    try:
        result = await dt.ManageDocumentTool().execute(
            json.dumps({"action": "delete"}), {"owner": "tester"}
        )
    finally:
        dt.set_active_document(None)
    assert result["exit_code"] == 1
    assert "document_id" in result["error"]
    assert _row(doc_id).is_active is True


@pytest.mark.asyncio
async def test_delete_with_id_moves_to_trash():
    doc_id = _doc("notes.md")
    result = await dt.ManageDocumentTool().execute(
        json.dumps({"action": "delete", "document_id": doc_id}),
        {"owner": "tester"},
    )
    assert result["exit_code"] == 0, result
    doc = _row(doc_id)
    assert doc.is_active is False
    assert doc.deleted_at is not None


# ── agent-loop approval ────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_agent_loop_pauses_before_deleting(monkeypatch):
    doc_id = _doc("notes.md")
    import src.agent_loop as agent_loop
    import src.tool_execution as tool_execution

    # manage_documents is admin-only in production; the test owner is a plain
    # local user, so grant admin for the execution half of this isolated test.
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
        + json.dumps({"action": "delete", "document_id": doc_id})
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
            [{"role": "user", "content": "delete that document"}],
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
    assert approval["question"] == 'Do you want to move "notes.md" to Trash?'
    assert [opt["label"] for opt in approval["options"]] == ["Allow once", "Deny"]
    assert _row(doc_id).is_active is True

    grant = tool_approval_store.consume(
        approval["approval_id"],
        decision="approve_task",
        owner="tester",
        session_id=None,
    )
    assert grant is not None
    assert grant.scope is ToolApprovalScope.SINGLE_ACTION
    assert grant.allow_remaining_actions is False

    await run(max_rounds=1, exact_approval=grant)
    doc = _row(doc_id)
    assert doc.is_active is False
    assert doc.deleted_at is not None
