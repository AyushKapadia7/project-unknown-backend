"""Top-level Jacquard design model.

``JacquardDesign`` is the single internal representation that every subsystem
operates on.  File parsers produce it; exporters consume it; validation rules
inspect it.

Grid layout
-----------
The grid is a flat list of ``Cell`` objects stored in **row-major order**
(pick 0 first, then pick 1, …).  A cell at warp *w*, pick *p* lives at
index ``p * warp_count + w``.

This mirrors how EP and JC files serialise their data, making round-trip
conversion straightforward and index arithmetic trivial.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, model_validator

from jacquard.model.cell import Cell
from jacquard.model.color import ColorDefinition
from jacquard.model.metadata import DesignMetadata


class JacquardDesign(BaseModel):
    """Complete Jacquard design: grid + palette + metadata."""

    warp_count: int = Field(gt=0)
    """Number of warp ends (columns)."""

    pick_count: int = Field(gt=0)
    """Number of picks / weft insertions (rows)."""

    grid: list[Cell]
    """Flat row-major grid.  Length must equal ``warp_count * pick_count``."""

    palette: list[ColorDefinition] = Field(default_factory=list)
    """Colour palette.  May be empty for monochrome designs."""

    metadata: DesignMetadata = Field(default_factory=DesignMetadata)
    """Optional non-structural metadata."""

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def cell_at(self, warp: int, pick: int) -> Cell:
        """Return the cell at the given warp (column) and pick (row)."""
        return self.grid[pick * self.warp_count + warp]

    # ------------------------------------------------------------------
    # Invariant checks
    # ------------------------------------------------------------------

    @model_validator(mode="after")
    def _grid_size_matches(self) -> "JacquardDesign":
        expected = self.warp_count * self.pick_count
        if len(self.grid) != expected:
            raise ValueError(
                f"grid length {len(self.grid)} != "
                f"warp_count({self.warp_count}) × pick_count({self.pick_count}) = {expected}"
            )
        return self

    @model_validator(mode="after")
    def _palette_ids_unique(self) -> "JacquardDesign":
        if self.palette:
            ids = [c.id for c in self.palette]
            if len(ids) != len(set(ids)):
                raise ValueError("palette contains duplicate color IDs")
        return self
