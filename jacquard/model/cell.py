"""Single cell in the Jacquard grid.

A cell sits at the intersection of one warp (vertical thread) and one pick
(horizontal thread / weft insertion).  The ``lift`` value tells the loom
whether to raise that warp for this pick:

  - lift = 1 → warp is raised (warp floats over weft)
  - lift = 0 → warp stays down (weft floats over warp)

``color_id`` is an optional reference into the design's palette.  It carries
*no* structural meaning for the loom — it is metadata used for visualisation
and colour-management in the CAD layer.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel


class Cell(BaseModel, frozen=True):
    """One warp × pick intersection."""

    lift: Literal[0, 1]
    """Loom command: 1 = raise warp, 0 = lower warp."""

    color_id: Optional[int] = None
    """Index into the design palette, or None if uncolored."""
