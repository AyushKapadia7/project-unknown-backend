"""Smoke tests for the core data model."""

import pytest
from pydantic import ValidationError

from jacquard.model import Cell, ColorDefinition, DesignMetadata, JacquardDesign


def _make_grid(warps: int, picks: int, lift: int = 0) -> list[Cell]:
    """Helper: create a uniform grid."""
    return [Cell(lift=lift) for _ in range(warps * picks)]


class TestCell:
    def test_valid_lift_values(self) -> None:
        assert Cell(lift=0).lift == 0
        assert Cell(lift=1).lift == 1

    def test_invalid_lift_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Cell(lift=2)  # type: ignore[arg-type]

    def test_color_id_optional(self) -> None:
        assert Cell(lift=1).color_id is None
        assert Cell(lift=1, color_id=3).color_id == 3

    def test_immutable(self) -> None:
        c = Cell(lift=1)
        with pytest.raises(ValidationError):
            c.lift = 0  # type: ignore[misc]


class TestColorDefinition:
    def test_rgb_bounds(self) -> None:
        ColorDefinition(id=0, r=0, g=0, b=0)
        ColorDefinition(id=1, r=255, g=255, b=255)
        with pytest.raises(ValidationError):
            ColorDefinition(id=2, r=256, g=0, b=0)

    def test_negative_id_rejected(self) -> None:
        with pytest.raises(ValidationError):
            ColorDefinition(id=-1, r=0, g=0, b=0)


class TestJacquardDesign:
    def test_minimal_design(self) -> None:
        d = JacquardDesign(
            warp_count=2,
            pick_count=2,
            grid=_make_grid(2, 2),
        )
        assert d.warp_count == 2
        assert d.pick_count == 2
        assert len(d.grid) == 4

    def test_grid_size_mismatch_rejected(self) -> None:
        with pytest.raises(ValidationError, match="grid length"):
            JacquardDesign(
                warp_count=2,
                pick_count=2,
                grid=_make_grid(2, 3),  # wrong size
            )

    def test_cell_at(self) -> None:
        grid = [
            Cell(lift=0), Cell(lift=1),  # pick 0
            Cell(lift=1), Cell(lift=0),  # pick 1
        ]
        d = JacquardDesign(warp_count=2, pick_count=2, grid=grid)
        assert d.cell_at(warp=1, pick=0).lift == 1
        assert d.cell_at(warp=0, pick=1).lift == 1

    def test_duplicate_palette_ids_rejected(self) -> None:
        with pytest.raises(ValidationError, match="duplicate color"):
            JacquardDesign(
                warp_count=1,
                pick_count=1,
                grid=[Cell(lift=0)],
                palette=[
                    ColorDefinition(id=0, r=0, g=0, b=0),
                    ColorDefinition(id=0, r=255, g=255, b=255),
                ],
            )

    def test_with_palette_and_metadata(self) -> None:
        d = JacquardDesign(
            warp_count=1,
            pick_count=1,
            grid=[Cell(lift=1, color_id=0)],
            palette=[ColorDefinition(id=0, name="Black", r=0, g=0, b=0)],
            metadata=DesignMetadata(name="Test", source_format="EP"),
        )
        assert d.palette[0].name == "Black"
        assert d.metadata.source_format == "EP"
