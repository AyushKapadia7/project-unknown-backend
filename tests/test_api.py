"""Tests for the FastAPI endpoints.

Uses FastAPI's TestClient (backed by httpx) so no real server is needed.
The test creates a DesignService from synthetic data and patches the
module-level singleton in app.py.
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path
from unittest.mock import patch

import pytest

# We need EP_FILE and HOOK_COUNT set before importing app.py, but we
# don't want to depend on a real file.  Instead, we create a tiny EP in
# a temp dir, set the env vars, then import the app module.

from jacquard.parsers.chinese_ep_importer import HEADER_SIZE


def _make_header(name: str = "API_TEST") -> bytes:
    header = bytearray(HEADER_SIZE)
    name_bytes = name.encode("ascii")[:24]
    header[6 : 6 + len(name_bytes)] = name_bytes
    return bytes(header)


def _make_ep_file(rows: list[list[int]], name: str = "API_TEST") -> bytes:
    hook_count = len(rows[0])
    body = bytearray()
    for row in rows:
        for byte_start in range(0, hook_count, 8):
            byte_val = 0
            for i in range(8):
                byte_val |= row[byte_start + i] << (7 - i)
            body.append(byte_val)
    return _make_header(name) + bytes(body)


# Build a small design: 8 hooks × 4 picks.
_ROWS = [
    [1, 0, 1, 0, 1, 0, 1, 0],
    [0, 1, 0, 1, 0, 1, 0, 1],
    [1, 1, 1, 1, 0, 0, 0, 0],
    [0, 0, 0, 0, 1, 1, 1, 1],
]


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory):
    """Create a TestClient with a synthetic EP loaded."""
    tmp = tmp_path_factory.mktemp("api")
    ep_path = tmp / "test.ep"
    ep_path.write_bytes(_make_ep_file(_ROWS))

    # Set env vars BEFORE importing app.
    with patch.dict(os.environ, {"EP_FILE": str(ep_path), "HOOK_COUNT": "8"}):
        # Force re-import so the module-level init runs with our env vars.
        import app as app_module

        importlib.reload(app_module)

        from fastapi.testclient import TestClient

        yield TestClient(app_module.app)


class TestDesignInfo:
    def test_returns_200(self, client) -> None:
        resp = client.get("/design/info")
        assert resp.status_code == 200

    def test_structure(self, client) -> None:
        data = client.get("/design/info").json()
        assert data["warp_count"] == 8
        assert data["pick_count"] == 4
        assert data["metadata"]["source_format"] == "EP"


class TestDesignPicks:
    def test_first_pick(self, client) -> None:
        resp = client.get("/design/picks", params={"start": 0, "count": 1})
        assert resp.status_code == 200
        data = resp.json()
        assert data["start"] == 0
        assert data["count"] == 1
        assert data["rows"] == [_ROWS[0]]

    def test_all_picks(self, client) -> None:
        data = client.get("/design/picks", params={"start": 0, "count": 4}).json()
        assert data["count"] == 4
        assert data["rows"] == _ROWS

    def test_offset(self, client) -> None:
        data = client.get("/design/picks", params={"start": 2, "count": 1}).json()
        assert data["rows"] == [_ROWS[2]]

    def test_count_clamped(self, client) -> None:
        data = client.get("/design/picks", params={"start": 3, "count": 100}).json()
        assert data["count"] == 1  # only pick 3 remains

    def test_start_beyond_end_returns_400(self, client) -> None:
        resp = client.get("/design/picks", params={"start": 4, "count": 1})
        assert resp.status_code == 400

    def test_negative_start_returns_422(self, client) -> None:
        resp = client.get("/design/picks", params={"start": -1, "count": 1})
        assert resp.status_code == 422  # FastAPI query validation

    def test_zero_count_returns_422(self, client) -> None:
        resp = client.get("/design/picks", params={"start": 0, "count": 0})
        assert resp.status_code == 422

    def test_count_over_1000_returns_422(self, client) -> None:
        resp = client.get("/design/picks", params={"start": 0, "count": 1001})
        assert resp.status_code == 422
