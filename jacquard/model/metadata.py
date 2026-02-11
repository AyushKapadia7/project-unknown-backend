"""Design-level metadata.

Stores information that is not part of the weave structure itself but is
needed for correct EP/JC round-tripping and for the frontend UI.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class DesignMetadata(BaseModel):
    """Non-structural information about a Jacquard design."""

    name: Optional[str] = None
    """Design / file name."""

    author: Optional[str] = None
    """Designer or company."""

    source_format: Optional[str] = None
    """Original file format the design was imported from (e.g. "EP", "JC")."""

    notes: Optional[str] = None
    """Free-form notes."""
