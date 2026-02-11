"""Core internal data model for Jacquard designs.

The model uses a strict coordinate system:
  - 1 cell = 1 warp (column) × 1 pick (row)
  - warp index increases left → right
  - pick index increases bottom → top (loom convention)

All file formats (EP, JC, etc.) are converted into this model
before any processing, and exported back from it.
"""

from jacquard.model.design import JacquardDesign
from jacquard.model.cell import Cell
from jacquard.model.color import ColorDefinition
from jacquard.model.metadata import DesignMetadata

__all__ = [
    "JacquardDesign",
    "Cell",
    "ColorDefinition",
    "DesignMetadata",
]
