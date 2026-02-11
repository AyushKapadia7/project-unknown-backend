"""Chunk-based, read-only access to a loaded Jacquard design.

Why chunk-based?
----------------
A typical Jacquard design (e.g. 2688 hooks × 32 903 picks) has ~88 million
cells.  Materializing each as a Python object would consume 15–20 GB of
RAM and take minutes to serialise.  Professional CAD systems never do this.
They keep the raw binary in memory and decode only the slice the user is
looking at — typically a viewport of a few hundred picks.

This service follows the same principle:

1. The EP file is read **once**; the header is parsed, the raw lift body
   is kept as a ``bytes`` object (~11 MB for the sample file).
2. ``get_design_info()`` returns lightweight metadata (instant).
3. ``get_picks(start, count)`` decodes only the requested rows on the
   fly.  Decoding 100 picks of 2688 hooks takes microseconds.

Everything returned is plain Python (dicts, lists of ints) — directly
JSON-serialisable, ready for a future API layer.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jacquard.parsers.chinese_ep_importer import (
    HEADER_SIZE,
    BitOrder,
    _extract_header_name,
    _unpack_row,
)
from jacquard.parsers.ep_errors import EpImportError


class DesignService:
    """Provides chunk-based, read-only access to a loaded EP design.

    Typical usage::

        svc = DesignService.from_ep("samples/design.ep", hook_count=2688)
        info = svc.get_design_info()
        rows = svc.get_picks(start_pick=0, count=100)
    """

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(
        self,
        *,
        body: bytes,
        hook_count: int,
        pick_count: int,
        bytes_per_pick: int,
        bit_order: BitOrder,
        name: str | None,
    ) -> None:
        self._body = body
        self._hook_count = hook_count
        self._pick_count = pick_count
        self._bytes_per_pick = bytes_per_pick
        self._bit_order = bit_order
        self._name = name

    @classmethod
    def from_ep(
        cls,
        file_path: str | Path,
        hook_count: int,
        *,
        bit_order: BitOrder = BitOrder.MSB_FIRST,
    ) -> "DesignService":
        """Load a Chinese EP file and return a ready-to-query service.

        The file is read once.  Only the raw lift body (~11 MB for a
        typical 2688×32 903 design) is kept in memory — no Cell objects
        are created.

        Parameters
        ----------
        file_path:
            Path to the ``.ep`` file.
        hook_count:
            Number of hooks (warp ends).  User-provided.
        bit_order:
            Bit numbering convention.  Defaults to MSB-first.
        """
        path = Path(file_path)
        if not path.is_file():
            raise EpImportError(f"File not found: {path}")

        data = path.read_bytes()
        if not data:
            raise EpImportError(f"File is empty: {path}")

        return cls.from_bytes(
            data,
            hook_count,
            bit_order=bit_order,
            source_name=path.name,
        )

    @classmethod
    def from_bytes(
        cls,
        data: bytes,
        hook_count: int,
        *,
        bit_order: BitOrder = BitOrder.MSB_FIRST,
        source_name: str | None = None,
    ) -> "DesignService":
        """Create a service from raw EP bytes (header + body).

        Useful for testing without touching the filesystem.
        """
        if hook_count <= 0:
            raise EpImportError(f"hook_count must be positive, got {hook_count}")
        if len(data) <= HEADER_SIZE:
            raise EpImportError(
                f"File too small ({len(data)} bytes). "
                f"Expected at least {HEADER_SIZE + 1} bytes "
                f"({HEADER_SIZE}-byte header + lift data)."
            )

        header_name = _extract_header_name(data)
        name = source_name or header_name

        body = data[HEADER_SIZE:]
        bytes_per_pick = (hook_count + 7) // 8

        if len(body) % bytes_per_pick != 0:
            raise EpImportError(
                f"Body size ({len(body)} bytes) is not evenly divisible by "
                f"bytes_per_pick ({bytes_per_pick}, from hook_count={hook_count}). "
                f"Remainder: {len(body) % bytes_per_pick} byte(s). "
                f"Check that hook_count is correct for this file."
            )

        pick_count = len(body) // bytes_per_pick

        return cls(
            body=body,
            hook_count=hook_count,
            pick_count=pick_count,
            bytes_per_pick=bytes_per_pick,
            bit_order=bit_order,
            name=name,
        )

    # ------------------------------------------------------------------
    # Public queries
    # ------------------------------------------------------------------

    def get_design_info(self) -> dict[str, Any]:
        """Return lightweight design metadata.

        Returns a plain dict, directly JSON-serialisable::

            {
                "warp_count": 2688,
                "pick_count": 32903,
                "metadata": {"name": "PTD021-2", "source_format": "EP"}
            }
        """
        return {
            "warp_count": self._hook_count,
            "pick_count": self._pick_count,
            "metadata": {
                "name": self._name,
                "source_format": "EP",
            },
        }

    def get_picks(self, start_pick: int, count: int) -> list[list[int]]:
        """Decode a contiguous range of picks on the fly.

        Parameters
        ----------
        start_pick:
            Zero-based index of the first pick to return.
        count:
            Number of picks to return.  Clamped to available range
            (never raises for a count that overshoots the end).

        Returns
        -------
        list[list[int]]
            Each inner list has ``warp_count`` elements, each 0 or 1.
            Outer list is ordered pick 0 … pick N.

        Raises
        ------
        ValueError
            If *start_pick* is negative or beyond the last pick.
        """
        if start_pick < 0:
            raise ValueError(f"start_pick must be >= 0, got {start_pick}")
        if start_pick >= self._pick_count:
            raise ValueError(
                f"start_pick ({start_pick}) >= pick_count ({self._pick_count})"
            )

        # Clamp count so callers don't need to know the exact pick_count.
        end_pick = min(start_pick + count, self._pick_count)

        rows: list[list[int]] = []
        for pick_idx in range(start_pick, end_pick):
            offset = pick_idx * self._bytes_per_pick
            row_bytes = self._body[offset : offset + self._bytes_per_pick]
            rows.append(_unpack_row(row_bytes, self._hook_count, self._bit_order))

        return rows
