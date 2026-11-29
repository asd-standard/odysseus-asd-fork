"""Tests for the PZS download endpoint used by `pzs-outline` chat fences."""

import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

import routes.pzs_routes as pzs_routes


def _client(monkeypatch):
    monkeypatch.setattr(pzs_routes, "require_authenticated_request", lambda request: "")
    app = FastAPI()
    app.include_router(pzs_routes.setup_pzs_routes())
    return TestClient(app)


_COMPACT_SPEC = {
    "header": "# Compact Board\nSubtitle",
    "columns": ["## Left\n- a\n- b", "## Right\n- c\n- d"],
}


def test_build_compact_spec(monkeypatch):
    client = _client(monkeypatch)
    res = client.post(
        "/api/pzs/build",
        json={"name": "compact.pzs", "spec": _COMPACT_SPEC},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["filename"] == "compact.pzs"
    assert data["content"].startswith("0\t0\t0")
    assert "StringMediaObject" in data["content"]
    assert "Compact%20Board" in data["content"]
    assert data["warnings"] == []


def test_build_rejects_overlap_by_default(monkeypatch):
    client = _client(monkeypatch)
    spec = {
        "objects": [
            {"text": "Title", "x": 0, "y": 0, "size_pt": 38},
            {"text": "Subtitle", "x": 0, "y": 52, "size_pt": 15},
        ]
    }
    res = client.post("/api/pzs/build", json={"name": "overlap.pzs", "spec": spec})
    assert res.status_code == 400
    assert "overlapping" in res.json()["detail"]


def test_build_allows_intentional_overlap(monkeypatch):
    client = _client(monkeypatch)
    spec = {
        "objects": [
            {"text": "Title", "x": 0, "y": 0, "size_pt": 38},
            {"text": "Subtitle", "x": 0, "y": 52, "size_pt": 15},
        ],
        "allow_overlap": True,
    }
    res = client.post("/api/pzs/build", json={"name": "overlap.pzs", "spec": spec})
    assert res.status_code == 200
    assert "overlaps" in res.json()["warnings"][0]


def test_build_rejects_invalid_spec(monkeypatch):
    client = _client(monkeypatch)
    res = client.post(
        "/api/pzs/build",
        json={"name": "bad.pzs", "spec": {"columns": "not a list"}},
    )
    assert res.status_code == 400
    assert "columns" in res.json()["detail"]


def test_build_rejects_invalid_json(monkeypatch):
    client = _client(monkeypatch)
    res = client.post(
        "/api/pzs/build",
        content="not json",
        headers={"Content-Type": "application/json"},
    )
    assert res.status_code == 400


def test_build_sanitizes_filename(monkeypatch):
    client = _client(monkeypatch)
    res = client.post(
        "/api/pzs/build",
        json={"name": "../../evil board", "spec": _COMPACT_SPEC},
    )
    assert res.status_code == 200
    name = res.json()["filename"]
    assert name.endswith(".pzs")
    assert "/" not in name and "\\" not in name


def test_build_rejects_oversized_body(monkeypatch):
    client = _client(monkeypatch)
    payload = json.dumps(
        {"name": "big.pzs", "spec": {"header": "x" * pzs_routes.MAX_BODY_BYTES}}
    )
    res = client.post(
        "/api/pzs/build",
        content=payload,
        headers={"Content-Type": "application/json"},
    )
    assert res.status_code == 413
