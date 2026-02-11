"""Tests for the Chinese EP importer."""

from pathlib import Path

import pytest

from jacquard.parsers import BitOrder, EpImportError, HEADER_SIZE, import_ep, parse_ep_bytes


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


def _make_header(name: str = "TEST") -> bytes:
    """Build a 34-byte EP header with the given design name."""
    header = bytearray(HEADER_SIZE)
    # Bytes 6–29: null-terminated ASCII name, zero-padded.
    name_bytes = name.encode("ascii")[:24]
    header[6 : 6 + len(name_bytes)] = name_bytes
    return bytes(header)


def _make_ep_file(rows: list[list[int]], name: str = "TEST") -> bytes:
    """Build a complete EP file (header + body) from human-readable bit rows.

    Each inner list is one pick of lift values (0 or 1).
    All rows must be the same length and that length must be a multiple of 8.
    Bits are packed MSB-first.
    """
    hook_count = len(rows[0])
    assert hook_count % 8 == 0, "helper requires byte-aligned hook_count"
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
# Basic import
# ------------------------------------------------------------------


class TestParseEpBytes:
    def test_single_pick_all_zeros(self) -> None:
        data = _make_ep_file([[0, 0, 0, 0, 0, 0, 0, 0]])
        design = parse_ep_bytes(data, hook_count=8)
        assert design.warp_count == 8
        assert design.pick_count == 1
        assert all(c.lift == 0 for c in design.grid)

    def test_single_pick_all_ones(self) -> None:
        data = _make_ep_file([[1, 1, 1, 1, 1, 1, 1, 1]])
        design = parse_ep_bytes(data, hook_count=8)
        assert all(c.lift == 1 for c in design.grid)

    def test_two_picks(self) -> None:
        rows = [
            [1, 0, 1, 0, 1, 0, 1, 0],
            [0, 1, 0, 1, 0, 1, 0, 1],
        ]
        data = _make_ep_file(rows)
        design = parse_ep_bytes(data, hook_count=8)
        assert design.pick_count == 2
        # Pick 0
        assert design.cell_at(warp=0, pick=0).lift == 1
        assert design.cell_at(warp=1, pick=0).lift == 0
        # Pick 1
        assert design.cell_at(warp=0, pick=1).lift == 0
        assert design.cell_at(warp=1, pick=1).lift == 1

    def test_16_hooks_pattern(self) -> None:
        """Two bytes per pick, specific bit pattern."""
        row = [1, 1, 0, 0, 1, 1, 0, 0, 0, 0, 1, 1, 0, 0, 1, 1]
        data = _make_ep_file([row])
        design = parse_ep_bytes(data, hook_count=16)
        lifts = [design.cell_at(warp=w, pick=0).lift for w in range(16)]
        assert lifts == row

    def test_pick_count_inferred(self) -> None:
        rows = [[0] * 16 for _ in range(5)]
        data = _make_ep_file(rows)
        design = parse_ep_bytes(data, hook_count=16)
        assert design.pick_count == 5

    def test_grid_is_row_major(self) -> None:
        """Verify grid[0..warp_count-1] is pick 0, etc."""
        rows = [
            [1, 0, 0, 0, 0, 0, 0, 0],  # pick 0: only warp 0 raised
            [0, 0, 0, 0, 0, 0, 0, 1],  # pick 1: only warp 7 raised
        ]
        data = _make_ep_file(rows)
        design = parse_ep_bytes(data, hook_count=8)
        assert design.grid[0].lift == 1
        assert design.grid[7].lift == 0
        assert design.grid[8].lift == 0
        assert design.grid[15].lift == 1


# ------------------------------------------------------------------
# Header / metadata
# ------------------------------------------------------------------


class TestHeader:
    def test_name_extracted_from_header(self) -> None:
        data = _make_ep_file([[0] * 8], name="MY_DESIGN")
        design = parse_ep_bytes(data, hook_count=8)
        assert design.metadata.name == "MY_DESIGN"

    def test_source_name_overrides_header_name(self) -> None:
        data = _make_ep_file([[0] * 8], name="HEADER_NAME")
        design = parse_ep_bytes(data, hook_count=8, source_name="file.ep")
        assert design.metadata.name == "file.ep"

    def test_empty_header_name(self) -> None:
        data = _make_ep_file([[0] * 8], name="")
        # No source_name, empty header name → None
        design = parse_ep_bytes(data, hook_count=8)
        assert design.metadata.name is None

    def test_source_format_is_ep(self) -> None:
        data = _make_ep_file([[0] * 8])
        design = parse_ep_bytes(data, hook_count=8)
        assert design.metadata.source_format == "EP"


# ------------------------------------------------------------------
# Bit order
# ------------------------------------------------------------------


class TestBitOrder:
    def test_msb_first_is_default(self) -> None:
        # 0xA0 = 1010_0000 → MSB-first: [1,0,1,0,0,0,0,0]
        data = _make_header() + bytes([0xA0])
        design = parse_ep_bytes(data, hook_count=8)
        lifts = [design.cell_at(warp=w, pick=0).lift for w in range(8)]
        assert lifts == [1, 0, 1, 0, 0, 0, 0, 0]

    def test_lsb_first(self) -> None:
        # 0xA0 = 1010_0000 → LSB-first: [0,0,0,0,0,1,0,1]
        data = _make_header() + bytes([0xA0])
        design = parse_ep_bytes(data, hook_count=8, bit_order=BitOrder.LSB_FIRST)
        lifts = [design.cell_at(warp=w, pick=0).lift for w in range(8)]
        assert lifts == [0, 0, 0, 0, 0, 1, 0, 1]

    def test_msb_and_lsb_differ(self) -> None:
        data = _make_header() + bytes([0xC0])  # 1100_0000
        msb = parse_ep_bytes(data, hook_count=8, bit_order=BitOrder.MSB_FIRST)
        lsb = parse_ep_bytes(data, hook_count=8, bit_order=BitOrder.LSB_FIRST)
        msb_lifts = [msb.cell_at(warp=w, pick=0).lift for w in range(8)]
        lsb_lifts = [lsb.cell_at(warp=w, pick=0).lift for w in range(8)]
        assert msb_lifts == [1, 1, 0, 0, 0, 0, 0, 0]
        assert lsb_lifts == [0, 0, 0, 0, 0, 0, 1, 1]


# ------------------------------------------------------------------
# Validation / error cases
# ------------------------------------------------------------------


class TestValidation:
    def test_data_too_small_rejected(self) -> None:
        """Data shorter than or equal to 34 bytes has no body."""
        with pytest.raises(EpImportError, match="too small"):
            parse_ep_bytes(b"\x00" * HEADER_SIZE, hook_count=8)

    def test_zero_hook_count_rejected(self) -> None:
        data = _make_header() + b"\x00"
        with pytest.raises(EpImportError, match="positive"):
            parse_ep_bytes(data, hook_count=0)

    def test_negative_hook_count_rejected(self) -> None:
        data = _make_header() + b"\x00"
        with pytest.raises(EpImportError, match="positive"):
            parse_ep_bytes(data, hook_count=-1)

    def test_body_not_divisible_rejected(self) -> None:
        # Body = 3 bytes, bytes_per_pick for hook_count=16 is 2 → 3 % 2 = 1
        data = _make_header() + b"\x00\x00\x00"
        with pytest.raises(EpImportError, match="not evenly divisible"):
            parse_ep_bytes(data, hook_count=16)

    def test_error_message_includes_details(self) -> None:
        data = _make_header() + b"\x00\x00\x00"
        with pytest.raises(EpImportError) as exc_info:
            parse_ep_bytes(data, hook_count=16)
        msg = str(exc_info.value)
        assert "3 bytes" in msg
        assert "bytes_per_pick (2" in msg
        assert "hook_count=16" in msg
        assert "Remainder: 1" in msg


# ------------------------------------------------------------------
# File-based import
# ------------------------------------------------------------------


class TestImportEp:
    def test_reads_from_file(self, tmp_path: Path) -> None:
        data = _make_ep_file([[1, 0, 1, 0, 1, 0, 1, 0]])
        ep_file = tmp_path / "test.ep"
        ep_file.write_bytes(data)
        design = import_ep(ep_file, hook_count=8)
        assert design.warp_count == 8
        assert design.pick_count == 1
        # source_name (filename) overrides header name
        assert design.metadata.name == "test.ep"

    def test_file_not_found(self) -> None:
        with pytest.raises(EpImportError, match="not found"):
            import_ep(Path("C:/nonexistent/file.ep"), hook_count=8)

    def test_empty_file(self, tmp_path: Path) -> None:
        ep_file = tmp_path / "empty.ep"
        ep_file.write_bytes(b"")
        with pytest.raises(EpImportError, match="empty"):
            import_ep(ep_file, hook_count=8)
