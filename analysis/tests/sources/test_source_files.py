"""Kaynak dosyası okuyucuları (D-080): TÜİK .xls ve geoBoundaries GeoJSON."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
import xlwt
from shapely import wkt as shapely_wkt

from tayers_analysis.shared.application.errors import InputDataError
from tayers_analysis.shared.domain.geo import BoundingBox, Coordinate
from tayers_analysis.shared.infrastructure.geo.boundaries import ShapelyBoundary
from tayers_analysis.sources.domain.boundaries import BoundaryLevel, BoundaryRecord
from tayers_analysis.sources.domain.tuik import RegisteredSettlement, SettlementKind
from tayers_analysis.sources.infrastructure.boundary_files import GeoBoundariesFileReader
from tayers_analysis.sources.infrastructure.tuik_reader import AdnksXlsReader

# -- TÜİK .xls --------------------------------------------------------------------------------


def write_xls(path: Path, rows: Sequence[Sequence[object]]) -> Path:
    book = xlwt.Workbook()
    sheet = book.add_sheet("Sheet0")
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            sheet.write(r, c, value)
    book.save(str(path))
    return path


MEDAS_HEADER: list[list[object]] = [
    ["", "", "Sütunlar"],
    ["Satırlar", "", "Belediye, Köy Ve Mahalle Nüfusları"],
    ["", "", "Ölçüm bazında"],
    ["", "", ""],
]


def test_reads_villages_and_neighbourhoods_with_year_carried_down(tmp_path: Path) -> None:
    path = write_xls(
        tmp_path / "t.xls",
        [
            *MEDAS_HEADER,
            ["2025", "Muğla(Bodrum/Bodrum Bel./Akçaalan Mah.)-197797", 9299.0],
            ["", "Aydın(Kuyucak/Kuyucak Bel./Beşeylül (Merkez) Mah.)-144355", 12],
            [2024.0, "Sivas(Divriği/Gözecik (Merkez Bucağı) Köy.)-28728", 40],
            ["", "", ""],
        ],
    )

    records = AdnksXlsReader().read(path)

    assert records == [
        RegisteredSettlement(
            "197797", 2025, "Muğla", "Bodrum", "Akçaalan", SettlementKind.NEIGHBOURHOOD, 9299
        ),
        RegisteredSettlement(
            "144355",
            2025,
            "Aydın",
            "Kuyucak",
            "Beşeylül (Merkez)",
            SettlementKind.NEIGHBOURHOOD,
            12,
        ),
        RegisteredSettlement(
            "28728", 2024, "Sivas", "Divriği", "Gözecik (Merkez Bucağı)", SettlementKind.VILLAGE, 40
        ),
    ]


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([*MEDAS_HEADER], "bulunamadı"),
        ([*MEDAS_HEADER, ["", "Muğla(Bodrum/X Mah.)-1", 5]], "yıl bilgisi"),
        ([*MEDAS_HEADER, ["2025", "Muğla(Bodrum/X Mah.)-1", 5], ["", "Toplam", 5]], "tanınmayan"),
        ([*MEDAS_HEADER, ["2025", "Muğla(Bodrum/X Bel.)-1", 5]], "köy ya da mahalle"),
        ([*MEDAS_HEADER, ["2025", "Muğla(Bodrum/X Mah.)-1", "?"]], "satır 5"),
    ],
)
def test_rejects_unexpected_layouts(tmp_path: Path, rows: list[list[object]], message: str) -> None:
    with pytest.raises(InputDataError, match=message):
        AdnksXlsReader().read(write_xls(tmp_path / "t.xls", rows))


def test_table_with_split_population_columns_is_rejected(tmp_path: Path) -> None:
    path = write_xls(
        tmp_path / "t.xls",
        [*MEDAS_HEADER, ["2025", "Muğla(Bodrum/Bodrum Bel./X Mah.)-1", 5, 6]],
    )

    with pytest.raises(InputDataError, match="toplam nüfus"):
        AdnksXlsReader().read(path)


def test_truncated_xls_is_an_input_error(tmp_path: Path) -> None:
    full = write_xls(tmp_path / "t.xls", [*MEDAS_HEADER, ["2025", "Muğla(B/B Bel./X Mah.)-1", 5]])
    full.write_bytes(full.read_bytes()[:700])

    with pytest.raises(InputDataError, match="açılamadı"):
        AdnksXlsReader().read(full)


def test_unreadable_xls_is_an_input_error(tmp_path: Path) -> None:
    broken = tmp_path / "t.xls"
    broken.write_bytes(b"not an excel file")

    with pytest.raises(InputDataError, match=r"t\.xls"):
        AdnksXlsReader().read(broken)


# -- geoBoundaries ----------------------------------------------------------------------------


def square(west: float, south: float, size: float) -> dict[str, Any]:
    ring = [
        [west, south],
        [west + size, south],
        [west + size, south + size],
        [west, south + size],
        [west, south],
    ]
    return {"type": "Polygon", "coordinates": [ring]}


def write_geojson(path: Path, features: list[tuple[str, dict[str, Any]]]) -> Path:
    path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {"type": "Feature", "properties": {"shapeName": n}, "geometry": g}
                    for n, g in features
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def boundary_files(tmp_path: Path) -> tuple[Path, Path]:
    adm1 = write_geojson(
        tmp_path / "adm1.geojson", [("Muğla", square(28, 37, 2)), ("Aydın", square(28, 39, 1))]
    )
    adm2 = write_geojson(
        tmp_path / "adm2.geojson",
        [
            ("Bodrum", square(28, 37, 1)),
            ("Milas", square(29, 37, 1)),
            ("Efeler", square(28, 39, 1)),
        ],
    )
    return adm1, adm2


def test_reads_all_provinces_and_assigns_districts_by_containment(
    boundary_files: tuple[Path, Path],
) -> None:
    records = GeoBoundariesFileReader().read_all(*boundary_files)

    keyed = {(r.level, r.province, r.name): r for r in records}
    assert set(keyed) == {
        (BoundaryLevel.PROVINCE, "Muğla", "Muğla"),
        (BoundaryLevel.PROVINCE, "Aydın", "Aydın"),
        (BoundaryLevel.DISTRICT, "Muğla", "Bodrum"),
        (BoundaryLevel.DISTRICT, "Muğla", "Milas"),
        (BoundaryLevel.DISTRICT, "Aydın", "Efeler"),
    }
    assert all(r.wkt.startswith("MULTIPOLYGON") for r in records)


def test_shapely_boundary_contains_and_search_buffer() -> None:
    bodrum = ShapelyBoundary(
        shapely_wkt.loads("POLYGON ((28 37, 29 37, 29 38, 28 38, 28 37))"), 1000
    )

    assert bodrum.contains(Coordinate(28.5, 37.5))
    assert not bodrum.contains(Coordinate(27.995, 37.5))
    assert bodrum.is_near(Coordinate(27.995, 37.5))  # ~440 m dışarıda; 1 km pay içinde.
    assert not bodrum.is_near(Coordinate(27.9, 37.5))
    assert bodrum.bounds == BoundingBox(28, 37, 29, 38)
    assert bodrum.wkt.startswith("MULTIPOLYGON")
    with pytest.raises(InputDataError, match="poligon"):
        ShapelyBoundary(shapely_wkt.loads("POINT (0 0)"), 0)


@pytest.mark.parametrize(
    ("adm1", "adm2", "message"),
    [
        ([], [], "il bulunamadı"),
        ([("Muğla", square(0, 0, 1)), ("Muğla", square(3, 3, 1))], [], "iki kez"),
        ([("Muğla", square(0, 0, 1))], [("Uzak", square(5, 5, 1))], "hiçbir ilin içinde"),
        (
            [("Muğla", square(0, 0, 2))],
            [("Bodrum", square(0, 0, 1)), ("Bodrum", square(1, 0, 1))],
            "iki kez",
        ),
        ([("Muğla", {"type": "Point", "coordinates": [0, 0]})], [], "poligon değil"),
    ],
)
def test_boundary_errors(
    tmp_path: Path,
    adm1: list[tuple[str, dict[str, Any]]],
    adm2: list[tuple[str, dict[str, Any]]],
    message: str,
) -> None:
    files = write_geojson(tmp_path / "a1.json", adm1), write_geojson(tmp_path / "a2.json", adm2)

    with pytest.raises(InputDataError, match=message):
        GeoBoundariesFileReader().read_all(*files)


def test_unreadable_or_invalid_boundary_files(tmp_path: Path) -> None:
    missing = tmp_path / "yok.json"
    not_collection = tmp_path / "x.json"
    not_collection.write_text("[]", encoding="utf-8")
    bad_geometry = write_geojson(tmp_path / "g.json", [("Muğla", {"type": "Nope"})])

    for path, message in ((missing, "okunamadı"), (not_collection, "FeatureCollection")):
        with pytest.raises(InputDataError, match=message):
            GeoBoundariesFileReader().read_all(path, path)
    with pytest.raises(InputDataError, match="geometrisi"):
        GeoBoundariesFileReader().read_all(bad_geometry, bad_geometry)


def test_self_intersecting_boundary_is_repaired(tmp_path: Path) -> None:
    bowtie = {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]}
    files = (
        write_geojson(tmp_path / "a1.json", [("Muğla", square(-1, -1, 3))]),
        write_geojson(tmp_path / "a2.json", [("Bodrum", bowtie)]),
    )

    records = GeoBoundariesFileReader().read_all(*files)

    bodrum = next(r for r in records if r.name == "Bodrum")
    assert ShapelyBoundary(shapely_wkt.loads(bodrum.wkt), 0).contains(Coordinate(0.9, 0.5))


def test_boundary_record_rules() -> None:
    with pytest.raises(ValueError, match="aynı olmalı"):
        BoundaryRecord(BoundaryLevel.PROVINCE, "Muğla", "Bodrum", "MULTIPOLYGON EMPTY")
    with pytest.raises(ValueError, match="boş olamaz"):
        BoundaryRecord(BoundaryLevel.DISTRICT, " ", "Bodrum", "MULTIPOLYGON EMPTY")
