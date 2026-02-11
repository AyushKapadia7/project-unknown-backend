"""Read-only importer for Chinese / vendor-custom EP files.

EP file format (as handled here)
--------------------------------
- Binary file with a **34-byte header** followed by raw lift data.
- 1 bit = 1 hook lift (1 = raise warp, 0 = lower warp).
- Rows are **byte-aligned**: each pick occupies ``ceil(hook_count / 8)``
  bytes.  If hook_count is not a multiple of 8, the trailing bits in
  the last byte of each row are padding and are discarded.

Header layout (34 bytes)
~~~~~~~~~~~~~~~~~~~~~~~~
::

    Offset  Size  Content
    0-1     2     Format marker (LE uint16, observed: 8)
    2-5     4     Dimension / config data
    6-29    24    Null-terminated design name (ASCII, zero-padded)
    30-31   2     Reserved (zero)
    32-33   2     Hook-related field (LE uint16)

The header is **skipped** during import.  The design name is extracted
and stored in ``metadata.name``.

Why ``hook_count`` must be user-provided
----------------------------------------
Although the header contains hook-related data, it does not reliably
encode the full hook count in a documented way.  Different EP writers
use different conventions.  The file's raw lift data alone cannot
distinguish a 2688-hook × 1000-pick design from a 1344-hook × 2000-pick
design — both produce the same body size.  Only the operator who knows
the physical loom can supply the correct hook count.

Why orientation is NOT fixed yet
--------------------------------
Different EP producers use different conventions:

- **Bit order within a byte**: MSB-first (bit 7 = first hook) vs.
  LSB-first (bit 0 = first hook).
- **Warp direction**: left-to-right vs. right-to-left.
- **Pick direction**: bottom-to-top vs. top-to-bottom.

This importer preserves the raw bit layout and exposes a ``bit_order``
parameter.  Orientation will be confirmed via visual inspection and
can be layered on top later.
"""

from __future__ import annotations

from enum import Enum
from pathlib import Path

from jacquard.model.cell import Cell
from jacquard.model.design import JacquardDesign
from jacquard.model.metadata import DesignMetadata
from jacquard.parsers.ep_errors import EpImportError

# Known header size for the Chinese EP format.
HEADER_SIZE: int = 34

# Header region that contains the null-terminated ASCII design name.
_NAME_OFFSET: int = 6
_NAME_LENGTH: int = 24  # bytes 6–29


class BitOrder(Enum):
    """Bit numbering convention within each byte.

    MSB_FIRST: bit 7 of each byte is the first hook.
    LSB_FIRST: bit 0 of each byte is the first hook.
    """

    MSB_FIRST = "msb_first"
    LSB_FIRST = "lsb_first"


# ------------------------------------------------------------------
# Public API
# ------------------------------------------------------------------


def import_ep(
    file_path: str | Path,
    hook_count: int,
    *,
    bit_order: BitOrder = BitOrder.MSB_FIRST,
) -> JacquardDesign:
    """Import a Chinese-format EP file from disk.

    Parameters
    ----------
    file_path:
        Path to the ``.ep`` file.
    hook_count:
        Number of hooks (warp ends) on the loom.  Must be provided by
        the user — there is no reliable way to infer it from the file.
    bit_order:
        How bits within each byte map to hooks.  Defaults to MSB-first.

    Returns
    -------
    JacquardDesign
        ``warp_count = hook_count``, ``pick_count`` inferred from body size.

    Raises
    ------
    EpImportError
        If the file is missing, too small, or its body size is not
        consistent with the given *hook_count*.
    """
    path = Path(file_path)
    if not path.is_file():
        raise EpImportError(f"File not found: {path}")

    raw = path.read_bytes()
    if not raw:
        raise EpImportError(f"File is empty: {path}")

    return parse_ep_bytes(
        raw,
        hook_count,
        bit_order=bit_order,
        source_name=path.name,
    )


def parse_ep_bytes(
    data: bytes,
    hook_count: int,
    *,
    bit_order: BitOrder = BitOrder.MSB_FIRST,
    source_name: str | None = None,
) -> JacquardDesign:
    """Parse raw EP bytes (with header) into a :class:`JacquardDesign`.

    The conversion pipeline is:

    1. Strip the 34-byte header; extract the design name.
    2. ``bytes_per_pick = ceil(hook_count / 8)``
    3. Validate ``body_size % bytes_per_pick == 0``
    4. ``pick_count = body_size // bytes_per_pick``
    5. For each pick, read ``bytes_per_pick`` bytes, extract
       ``hook_count`` bits, discard padding → ``Cell(lift=…)``

    Parameters
    ----------
    data:
        Full file content **including** the 34-byte header.
    hook_count:
        Hooks (warp ends) per pick.
    bit_order:
        Bit numbering within each byte.
    source_name:
        Optional filename; overrides the name extracted from the header
        if provided.
    """
    if hook_count <= 0:
        raise EpImportError(f"hook_count must be positive, got {hook_count}")
    if len(data) <= HEADER_SIZE:
        raise EpImportError(
            f"File too small ({len(data)} bytes). "
            f"Expected at least {HEADER_SIZE + 1} bytes "
            f"({HEADER_SIZE}-byte header + lift data)."
        )

    # -- Header --------------------------------------------------------
    header_name = _extract_header_name(data)
    design_name = source_name or header_name

    # -- Body ----------------------------------------------------------
    body = data[HEADER_SIZE:]
    bytes_per_pick = (hook_count + 7) // 8  # ceil(hook_count / 8)

    if len(body) % bytes_per_pick != 0:
        raise EpImportError(
            f"Body size ({len(body)} bytes) is not evenly divisible by "
            f"bytes_per_pick ({bytes_per_pick}, from hook_count={hook_count}). "
            f"Remainder: {len(body) % bytes_per_pick} byte(s). "
            f"Check that hook_count is correct for this file."
        )

    pick_count = len(body) // bytes_per_pick

    # -- Grid ----------------------------------------------------------
    grid: list[Cell] = []
    for pick_idx in range(pick_count):
        row_start = pick_idx * bytes_per_pick
        row_bytes = body[row_start : row_start + bytes_per_pick]
        lifts = _unpack_row(row_bytes, hook_count, bit_order)
        grid.extend(Cell(lift=b) for b in lifts)

    return JacquardDesign(
        warp_count=hook_count,
        pick_count=pick_count,
        grid=grid,
        metadata=DesignMetadata(
            name=design_name,
            source_format="EP",
        ),
    )


# ------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------


def _extract_header_name(data: bytes) -> str | None:
    """Read the null-terminated ASCII name from the EP header.

    Returns ``None`` if the name region is all zeros.
    """
    raw = data[_NAME_OFFSET : _NAME_OFFSET + _NAME_LENGTH]
    # Truncate at the first null byte.
    null_pos = raw.find(b"\x00")
    if null_pos != -1:
        raw = raw[:null_pos]
    if not raw:
        return None
    try:
        return raw.decode("ascii")
    except UnicodeDecodeError:
        return None


def _unpack_row(
    row_bytes: bytes,
    hook_count: int,
    bit_order: BitOrder,
) -> list[int]:
    """Convert one pick's raw bytes into *hook_count* lift bits.

    Trailing padding bits (when hook_count is not a multiple of 8) are
    discarded.
    """
    bits: list[int] = []
    for byte_val in row_bytes:
        if bit_order is BitOrder.MSB_FIRST:
            for i in range(7, -1, -1):
                bits.append((byte_val >> i) & 1)
        else:
            for i in range(8):
                bits.append((byte_val >> i) & 1)
    return bits[:hook_count]
