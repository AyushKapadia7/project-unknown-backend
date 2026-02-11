"""Color definition for the design palette.

Each colour entry maps an integer ID to a human-readable name and an RGB
value.  Colours are stored separately from the grid so that palette changes
never require rewriting every cell.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class ColorDefinition(BaseModel, frozen=True):
    """A single palette entry."""

    id: int = Field(ge=0)
    """Unique palette index (referenced by ``Cell.color_id``)."""

    name: Optional[str] = None
    """Human-readable colour name (e.g. "Navy Warp")."""

    r: int = Field(ge=0, le=255)
    """Red channel (0–255)."""

    g: int = Field(ge=0, le=255)
    """Green channel (0–255)."""

    b: int = Field(ge=0, le=255)
    """Blue channel (0–255)."""
