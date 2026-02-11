"""Tests for DesignService — chunk-based EP access."""

from pathlib import Path

import pytest

from jacquard.parsers import BitOrder, EpImportError
from jacquard.parsers.chinese_ep_importer import HEADER_SIZE
from jacquard.services.design_service import DesignService


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


def _make_header(name: str = "TEST") -> bytes:
    header = bytearray(HEADER_SIZE)
    name_bytes = name.encode("ascii")[:24]
    header[6 : 6 + len(name_bytes)] = name_bytes
    return bytes(header)


def _make_ep_file(rows: list[list[int]], name: str = "TEST") -> bytes:
    """Header + body from human-readable bit rows (MSB-first, byte-aligned)."""
    hook_count = len(rows[0])
    assert hook_count % 8 == 0
    assert all(len(r) == hook_count for r in rows)

    body = bytearray()
    for row in rows:
        for byte_start in range(0, hook_count, 8):
            byte_val = 0
            for i in range(8):
                byte_val |= row[byte_start + i] << (7 - i)
            body.append(byte_val)
    return _make_header(name) + bytes(body)


# ------------------------------------------------------------------
# Construction
# ------------------------------------------------------------------


class TestConstruction:
    def test_from_bytes(self) -> None:
        data = _make_ep_file([[0] * 8, [1] * 8])
        svc = DesignService.from_bytes(data, hook_count=8)
        info = svc.get_design_info()
        assert info["warp_count"] == 8
        assert info["pick_count"] == 2

    def test_from_ep_file(self, tmp_path: Path) -> None:
        data = _make_ep_file([[1, 0] * 4])
        ep = tmp_path / "test.ep"
        ep.write_bytes(data)
        svc = DesignService.from_ep(ep, hook_count=8)
        assert svc.get_design_info()["pick_count"] == 1

    def test_file_not_found(self) -> None:
        with pytest.raises(EpImportError, match="not found"):
            DesignService.from_ep("C:/no/such/file.ep", hook_count=8)

    def test_file_too_small(self) -> None:
        with pytest.raises(EpImportError, match="too small"):
            DesignService.from_bytes(b"\x00" * HEADER_SIZE, hook_count=8)

    def test_bad_hook_count(self) -> None:
        data = _make_header() + b"\x00"
        with pytest.raises(EpImportError, match="positive"):
            DesignService.from_bytes(data, hook_count=0)

    def test_body_not_divisible(self) -> None:
        data = _make_header() + b"\x00\x00\x00"  # 3 bytes, hook_count=16 → bpp=2
        with pytest.raises(EpImportError, match="not evenly divisible"):
            DesignService.from_bytes(data, hook_count=16)


# ------------------------------------------------------------------
# get_design_info
# ------------------------------------------------------------------


class TestDesignInfo:
    def test_returns_dict(self) -> None:
        data = _make_ep_file([[0] * 16], name="MY_DESIGN")
        svc = DesignService.from_bytes(data, hook_count=16)
        info = svc.get_design_info()
        assert info == {
            "warp_count": 16,
            "pick_count": 1,
            "metadata": {
                "name": "MY_DESIGN",
                "source_format": "EP",
            },
        }

    def test_source_name_overrides_header(self) -> None:
        data = _make_ep_file([[0] * 8], name="HEADER")
        svc = DesignService.from_bytes(data, hook_count=8, source_name="file.ep")
        assert svc.get_design_info()["metadata"]["name"] == "file.ep"

    def test_json_serializable(self) -> None:
        import json

        data = _make_ep_file([[0] * 8])
        svc = DesignService.from_bytes(data, hook_count=8)
        # Should not raise
        json.dumps(svc.get_design_info())


# ------------------------------------------------------------------
# get_picks
# ------------------------------------------------------------------


class TestGetPicks:
    def _service(self, rows: list[list[int]]) -> DesignService:
        data = _make_ep_file(rows)
        return DesignService.from_bytes(data, hook_count=len(rows[0]))

    def test_single_pick(self) -> None:
        row = [1, 0, 1, 0, 1, 0, 1, 0]
        svc = self._service([row])
        result = svc.get_picks(start_pick=0, count=1)
        assert result == [row]

    def test_multiple_picks(self) -> None:
        rows = [
            [1, 0, 1, 0, 1, 0, 1, 0],
            [0, 1, 0, 1, 0, 1, 0, 1],
            [1, 1, 1, 1, 0, 0, 0, 0],
        ]
        svc = self._service(rows)
        result = svc.get_picks(start_pick=0, count=3)
        assert result == rows

    def test_start_offset(self) -> None:
        rows = [
            [0] * 8,
            [1] * 8,
            [0] * 8,
        ]
        svc = self._service(rows)
        result = svc.get_picks(start_pick=1, count=1)
        assert result == [[1] * 8]

    def test_count_clamped_to_end(self) -> None:
        rows = [[0] * 8, [1] * 8]
        svc = self._service(rows)
        # Requesting 100 picks when only 2 exist — should return 2, not raise.
        result = svc.get_picks(start_pick=0, count=100)
        assert len(result) == 2

    def test_count_clamped_from_offset(self) -> None:
        rows = [[0] * 8] * 5
        svc = self._service(rows)
        result = svc.get_picks(start_pick=3, count=100)
        assert len(result) == 2  # picks 3 and 4

    def test_negative_start_raises(self) -> None:
        svc = self._service([[0] * 8])
        with pytest.raises(ValueError, match="start_pick must be >= 0"):
            svc.get_picks(start_pick=-1, count=1)

    def test_start_beyond_end_raises(self) -> None:
        svc = self._service([[0] * 8])
        with pytest.raises(ValueError, match="start_pick.*>=.*pick_count"):
            svc.get_picks(start_pick=1, count=1)

    def test_returns_plain_ints(self) -> None:
        """Result must be JSON-serialisable (no Cell objects, no numpy)."""
        import json

        svc = self._service([[1, 0, 1, 0, 1, 0, 1, 0]])
        result = svc.get_picks(start_pick=0, count=1)
        # Should not raise
        json.dumps(result)

    def test_16_hook_pattern(self) -> None:
        row = [1, 1, 0, 0, 1, 1, 0, 0, 0, 0, 1, 1, 0, 0, 1, 1]
        svc = self._service([row])
        assert svc.get_picks(0, 1) == [row]


# ------------------------------------------------------------------
# Bit order
# ------------------------------------------------------------------


class TestBitOrder:
    def test_lsb_first(self) -> None:
        # 0xA0 = 1010_0000
        # MSB-first: [1,0,1,0,0,0,0,0]
        # LSB-first: [0,0,0,0,0,1,0,1]
        data = _make_header() + bytes([0xA0])
        svc = DesignService.from_bytes(data, hook_count=8, bit_order=BitOrder.LSB_FIRST)
        result = svc.get_picks(0, 1)
        assert result == [[0, 0, 0, 0, 0, 1, 0, 1]]

    def test_msb_first_default(self) -> None:
        data = _make_header() + bytes([0xA0])
        svc = DesignService.from_bytes(data, hook_count=8)
        result = svc.get_picks(0, 1)
        assert result == [[1, 0, 1, 0, 0, 0, 0, 0]]


# ------------------------------------------------------------------
# No Cell objects created
# ------------------------------------------------------------------


class TestNoFullGrid:
    def test_service_has_no_grid_attribute(self) -> None:
        """Confirm the service stores raw bytes, not Cell objects."""
        data = _make_ep_file([[0] * 8] * 10)
        svc = DesignService.from_bytes(data, hook_count=8)
        assert not hasattr(svc, "grid")
        assert not hasattr(svc, "_grid")
        # The body is raw bytes, not a list of Cells.
        assert isinstance(svc._body, bytes)
