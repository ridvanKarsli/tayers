from datetime import UTC, datetime
from pathlib import PurePosixPath

import pytest

from tayers_analysis.archive.domain.archive import ArchiveEntry, ArchiveReport, PlannedFile
from tayers_analysis.shared.domain.geo import BoundingBox

MUGLA = BoundingBox(26.9, 36.1, 29.95, 37.9)


class TestBoundingBox:
    @pytest.mark.parametrize(
        "box",
        [(30, 36, 29, 37), (27, 38, 28, 37), (-181, 0, 1, 1), (0, -91, 1, 1), (1, 1, 1, 2)],
    )
    def test_rejects_invalid_boxes(self, box: tuple[float, float, float, float]) -> None:
        with pytest.raises(ValueError, match="aralığı"):
            BoundingBox(*box)

    def test_one_degree_cells_cover_mugla(self) -> None:
        cells = list(MUGLA.grid_cells(1))

        assert cells == [(lat, lon) for lat in (36, 37) for lon in (26, 27, 28, 29)]

    def test_three_degree_cells_follow_worldcover_grid(self) -> None:
        assert list(MUGLA.grid_cells(3)) == [(36, 24), (36, 27)]

    def test_box_ending_on_a_grid_line_does_not_take_the_next_cell(self) -> None:
        assert list(BoundingBox(27.5, 36.5, 28.0, 37.0).grid_cells(1)) == [(36, 27)]

    def test_negative_coordinates_floor_correctly(self) -> None:
        assert list(BoundingBox(-0.5, -0.5, 0.5, 0.5).grid_cells(1)) == [
            (-1, -1),
            (-1, 0),
            (0, -1),
            (0, 0),
        ]

    def test_grid_step_must_be_positive(self) -> None:
        with pytest.raises(ValueError, match="pozitif"):
            list(MUGLA.grid_cells(0))

    def test_formats_as_firms_area(self) -> None:
        assert MUGLA.as_csv() == "26.9,36.1,29.95,37.9"


@pytest.mark.parametrize("name", ["../etc/passwd", "a/b.tif", "", ".."])
def test_planned_file_name_cannot_escape_its_folder(name: str) -> None:
    with pytest.raises(ValueError, match="klasör"):
        PlannedFile(file_name=name, locator="https://x")


def test_planned_file_requires_a_locator() -> None:
    with pytest.raises(ValueError, match="locator"):
        PlannedFile(file_name="a.tif", locator="")


class TestArchiveEntry:
    def _entry(self, path: str, at: datetime) -> ArchiveEntry:
        return ArchiveEntry("osm", PurePosixPath(path), at, "abc", "ODbL")

    def test_requires_relative_path(self) -> None:
        with pytest.raises(ValueError, match="göreli"):
            self._entry("/data/raw/osm/x.pbf", datetime(2026, 1, 1, tzinfo=UTC))

    def test_requires_timezone(self) -> None:
        with pytest.raises(ValueError, match="saat dilimi"):
            self._entry("raw/osm/x.pbf", datetime(2026, 1, 1))  # noqa: DTZ001


def test_report_is_empty_only_without_archived_or_duplicate_files() -> None:
    assert ArchiveReport("osm", missing=("x",)).is_empty
    assert not ArchiveReport("osm", duplicates=("raw/osm/x",)).is_empty


def test_report_succeeds_only_without_failures() -> None:
    assert ArchiveReport("osm", missing=("deniz.tif",)).succeeded
    assert not ArchiveReport("osm", failures=("a: hata",)).succeeded
