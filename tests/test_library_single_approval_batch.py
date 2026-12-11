"""Batched library approval actions are rejected before any card is created.

The agent loop could otherwise create only the first approval card in a round
and silently discard the remaining approval-required blocks. This pins the
single-approval guard and the model-facing rules.
"""

import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from tests.helpers.import_state import clear_fake_database_modules

clear_fake_database_modules()

import core.database as cdb
import src.agent_tools.library_tools as lt
from core.database import Folder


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


# ── classifier ─────────────────────────────────────────────────────────────


def test_classifier_flags_only_potential_approval_actions():
    assert lt.library_action_may_need_approval(
        "make_library_file",
        json.dumps({"name": "x.md", "content": "x", "folder": "Work"}),
    )
    assert lt.library_action_may_need_approval(
        "make_library_file",
        json.dumps({"name": "x.md", "content": "x", "folder_id": "folder-1"}),
    )
    assert not lt.library_action_may_need_approval(
        "make_library_file",
        json.dumps({"name": "x.md", "content": "x"}),
    )
    assert not lt.library_action_may_need_approval(
        "make_library_file",
        json.dumps({"name": "x.md", "content": "x", "folder": "unfiled"}),
    )

    for action in ("create", "move", "rename"):
        assert lt.library_action_may_need_approval(
            "manage_library_folders", json.dumps({"action": action})
        )
    assert not lt.library_action_may_need_approval(
        "manage_library_folders", json.dumps({"action": "list"})
    )

    for action in ("move", "rename", "delete", "tidy"):
        assert lt.library_action_may_need_approval(
            "manage_documents", json.dumps({"action": action})
        )
    for action in ("list", "read"):
        assert not lt.library_action_may_need_approval(
            "manage_documents", json.dumps({"action": action})
        )


# ── agent loop guard ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_batched_library_actions_are_blocked_without_a_card(monkeypatch):
    _folder("Work")
    import src.agent_loop as agent_loop

    monkeypatch.setattr(
        agent_loop, "get_setting", lambda key, default=None: default, raising=False
    )
    monkeypatch.setattr(agent_loop, "get_mcp_manager", lambda: None, raising=False)
    monkeypatch.setattr(agent_loop, "estimate_tokens", lambda *a, **k: 10)
    monkeypatch.setattr(
        agent_loop, "blocked_tools_for_owner", lambda owner: set(), raising=False
    )

    batched = (
        "```make_library_file\n"
        '{"name":"a.md","content":"a","folder":"Work"}\n'
        "```\n"
        "```make_library_file\n"
        '{"name":"b.md","content":"b","folder":"Work"}\n'
        "```"
    )
    single = (
        "```make_library_file\n"
        '{"name":"c.md","content":"c","folder":"Work"}\n'
        "```"
    )
    responses = [batched, single]

    async def fake_stream(*args, **kwargs):
        yield "data: " + json.dumps({"delta": responses.pop(0)}) + "\n\n"
        yield "data: [DONE]\n\n"

    async def should_not_execute(*args, **kwargs):
        raise AssertionError("library action executed without an approval card")

    monkeypatch.setattr(agent_loop, "stream_llm_with_fallback", fake_stream)
    monkeypatch.setattr(agent_loop, "execute_tool_block", should_not_execute)

    events = []
    async for chunk in agent_loop.stream_agent_loop(
        "http://local.test/v1",
        "small-local-model",
        [{"role": "user", "content": "create three files in Work"}],
        max_rounds=2,
        owner="tester",
        relevant_tools={"make_library_file", "list_library_files"},
    ):
        if chunk.startswith("data: ") and not chunk.startswith("data: [DONE]"):
            events.append(json.loads(chunk[6:]))

    first_round_outputs = [
        event
        for event in events
        if event.get("type") == "tool_output"
        and event.get("tool") == "make_library_file"
    ]
    blocked = [
        event
        for event in first_round_outputs
        if event.get("exit_code") == 1
        and "Only one approval-required library action" in (event.get("output") or "")
    ]
    assert len(blocked) == 2, events
    assert not any(event.get("type") == "ask_user" for event in events[: len(blocked)])
    assert not any(
        event.get("type") == "tool_output" and event.get("ask_user")
        for event in events
        if event.get("exit_code") == 1
    )

    # The follow-up single action still produces its normal approval card.
    approvals = [
        event.get("ask_user")
        for event in events
        if event.get("type") == "tool_output" and event.get("ask_user")
    ]
    assert approvals, events
    assert approvals[0]["question"] == (
        'Do you want to create "c.md" in "Work"?'
    )
    assert [opt["label"] for opt in approvals[0]["options"]] == [
        "Allow once",
        "Deny",
    ]


@pytest.mark.asyncio
async def test_single_approval_action_plus_reads_still_works(monkeypatch):
    _folder("Work")
    import src.agent_loop as agent_loop

    monkeypatch.setattr(
        agent_loop, "get_setting", lambda key, default=None: default, raising=False
    )
    monkeypatch.setattr(agent_loop, "get_mcp_manager", lambda: None, raising=False)
    monkeypatch.setattr(agent_loop, "estimate_tokens", lambda *a, **k: 10)
    monkeypatch.setattr(
        agent_loop, "blocked_tools_for_owner", lambda owner: set(), raising=False
    )

    response = (
        "```list_library_files\n"
        '{"folder":"Work"}\n'
        "```\n"
        "```make_library_file\n"
        '{"name":"c.md","content":"c","folder":"Work"}\n'
        "```"
    )

    async def fake_stream(*args, **kwargs):
        yield "data: " + json.dumps({"delta": response}) + "\n\n"
        yield "data: [DONE]\n\n"

    executed = []

    async def fake_execute(block, *args, **kwargs):
        executed.append(block.tool_type)
        return block.tool_type, {"output": "ok", "exit_code": 0}

    monkeypatch.setattr(agent_loop, "stream_llm_with_fallback", fake_stream)
    monkeypatch.setattr(agent_loop, "execute_tool_block", fake_execute)

    events = []
    async for chunk in agent_loop.stream_agent_loop(
        "http://local.test/v1",
        "small-local-model",
        [{"role": "user", "content": "check Work then create one file"}],
        max_rounds=1,
        owner="tester",
        relevant_tools={"make_library_file", "list_library_files"},
    ):
        if chunk.startswith("data: ") and not chunk.startswith("data: [DONE]"):
            events.append(json.loads(chunk[6:]))

    assert "list_library_files" in executed
    assert "make_library_file" not in executed
    approvals = [
        event.get("ask_user")
        for event in events
        if event.get("type") == "tool_output" and event.get("ask_user")
    ]
    assert approvals and approvals[0]["question"] == (
        'Do you want to create "c.md" in "Work"?'
    )


# ── prompt rules ───────────────────────────────────────────────────────────


def test_model_facing_rules_forbid_batched_approvals():
    root = Path(__file__).resolve().parents[1]
    loop_src = (root / "src/agent_loop.py").read_text(encoding="utf-8")
    schema_src = (root / "src/tool_schemas.py").read_text(encoding="utf-8")

    assert "Approval cards are ONE AT A TIME." in loop_src
    assert "Do NOT write confirmation questions yourself" in loop_src
    assert "list_library_files folder=<id|path|name>" in loop_src
    assert "Only one approval-required library action per turn" in loop_src
    assert "Only one approval-required library action per turn" in schema_src
    assert "Only one approval-required document action" in schema_src
