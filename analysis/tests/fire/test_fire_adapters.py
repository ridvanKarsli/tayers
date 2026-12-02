"""Yangın modülü adaptörleri: FIRMS okuyucusu, orman ölçümleri, yol birleştirme, rapor."""

import csv
import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from tayers_analysis.fire.application.ports import (
    ExposureRecord,
    FireReport,
    FireSite,
    FireSummary,
)
from tayers_analysis.fire.domain.history import HistoryWindow
from tayers_analysis.fire.domain.risk import RiskBreakdown, RiskScore
from tayers_analysis.fire.domain.static_sources import StaticSourceMask
from tayers_analysis.fire.infrastructure.exposure_meter import ShapelyExposureMeterFactory
from tayers_analysis.fire.infrastructure.fire_store import stitch
from tayers_analysis.fire.infrastructure.firms_reader import CsvFirmsReader
from tayers_analysis.fire.infrastructure.report_writer import CsvFireReportWriter
from tayers_analysis.shared.application.errors import InputDataError, OutputWriteError
from tayers_analysis.shared.domain.geo import Coordinate
from tayers_analysis.shared.infrastructure.geo.forest_grid import NumpyForestGrid

# -- FIRMS ------------------------------------------------------------------------------------

MODIS_HEADER = (
    "latitude,longitude,brightness,scan,track,acq_date,acq_time,satellite,instrument,"
    "confidence,version,bright_t31,frp,daynight,type"
)


BREAKDOWN = RiskBreakdown(45.0, 11.25, 0.0, 3.0, 2.0)


def _firms(tmp_path: Path, *rows: str, header: str = MODIS_HEADER) -> Path:
    path = tmp_path / "MODIS_SP_TUR_2021.csv"
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return path


def test_firms_reader_returns_every_row_with_its_kind(tmp_path: Path) -> None:
    path = _firms(
        tmp_path,
        "37.1,28.2,300,1,1,2021-07-28,1120,Aqua,MODIS,80,6.03,290,12,D,0",
        "38.4,27.1,320,1,1,2021-07-29,1120,Aqua,MODIS,90,6.03,290,40,D,2",  # sanayi
        "36.9,28.4,310,1,1,2021-08-01,0010,Terra,MODIS,60,6.03,290,9,N, 0 ",
    )

    readings = list(CsvFirmsReader().read(path))

    assert [(r.day, r.point, r.kind) for r in readings] == [
        (date(2021, 7, 28), Coordinate(28.2, 37.1), 0),
        (date(2021, 7, 29), Coordinate(27.1, 38.4), 2),
        (date(2021, 8, 1), Coordinate(28.4, 36.9), 0),
    ]


def test_near_real_time_rows_have_no_kind(tmp_path: Path) -> None:
    header = MODIS_HEADER.removesuffix(",type")
    path = _firms(
        tmp_path, "37.1,28.2,300,1,1,2026-10-28,1120,Aqua,MODIS,80,6.1NRT,290,12,D", header=header
    )

    (reading,) = CsvFirmsReader().read(path)

    assert (reading.day, reading.kind) == (date(2026, 10, 28), None)


def test_firms_reader_reports_bad_files(tmp_path: Path) -> None:
    with pytest.raises(InputDataError, match="acq_date"):
        list(CsvFirmsReader().read(_firms(tmp_path, header="latitude,longitude,type")))
    broken = _firms(tmp_path, "abc,28.2,300,1,1,2021-07-28,1120,Aqua,MODIS,80,6.03,290,12,D,0")
    with pytest.raises(InputDataError, match=r"MODIS_SP_TUR_2021\.csv:2"):
        list(CsvFirmsReader().read(broken))
    with pytest.raises(InputDataError, match="okunamadı"):
        list(CsvFirmsReader().read(tmp_path / "yok.csv"))


def test_reads_the_archived_availability_answer(tmp_path: Path) -> None:
    path = tmp_path / "FIRMS_AVAILABILITY.csv"
    path.write_text("data_id,min_date,max_date\nMODIS_SP,2000-11-01,2026-07-31\n", encoding="utf-8")

    assert CsvFirmsReader().availability(path).of("MODIS_SP") is not None
    path.write_text("bozuk", encoding="utf-8")
    with pytest.raises(InputDataError, match="FIRMS_AVAILABILITY"):
        CsvFirmsReader().availability(path)
    with pytest.raises(InputDataError, match="okunamadı"):
        CsvFirmsReader().availability(tmp_path / "yok.csv")


def test_static_source_mask_covers_only_nearby_points() -> None:
    mask = StaticSourceMask(2000)
    plant = Coordinate(27.80, 37.30)
    mask.add(plant)

    assert len(mask) == 1
    assert mask.covers(Coordinate(27.82, 37.30))  # ~1,8 km doğu (boylam hücresi dar)
    assert mask.covers(Coordinate(27.80, 37.317))  # ~1,9 km kuzey
    assert not mask.covers(Coordinate(27.83, 37.30))  # ~2,7 km
    assert not StaticSourceMask(2000).covers(plant)
    with pytest.raises(ValueError, match="pozitif"):
        StaticSourceMask(0)
    with pytest.raises(ValueError, match="en az 1"):
        StaticSourceMask(1000, 0)


def test_static_source_mask_keeps_only_persistent_sources() -> None:
    mask = StaticSourceMask(1000, min_detections=3)
    flare = Coordinate(41.0, 37.5)
    for offset in (0.0, 0.001, 0.002):  # aynı bacanın üç tespiti (~90 m arayla)
        mask.add(Coordinate(flare.lon + offset, flare.lat))
    mask.add(Coordinate(30.0, 38.0))  # tek seferlik

    assert mask.covers(Coordinate(41.005, 37.5))
    assert not mask.covers(Coordinate(30.0, 38.0))
    assert len(mask) == 3
    mask.add(Coordinate(30.0005, 38.0))
    mask.add(Coordinate(30.001, 38.0))
    assert mask.covers(Coordinate(30.0, 38.0))  # yeni tespitlerle kalıcı oldu


# -- orman ölçümleri --------------------------------------------------------------------------

CELL = 0.001  # ~100 m
WEST, NORTH = 28.0, 37.0


def _grid(ratios: np.ndarray) -> NumpyForestGrid:
    return NumpyForestGrid(ratios.astype(np.float32), WEST, NORTH, CELL)


def _square(lon: float, lat: float, half: float) -> str:
    return (
        f"MULTIPOLYGON((({lon - half} {lat - half},{lon + half} {lat - half},"
        f"{lon + half} {lat + half},{lon - half} {lat + half},{lon - half} {lat - half})))"
    )


def test_grid_cells_within_area_are_weighted_by_overlap() -> None:
    ratios = np.zeros((40, 40))
    ratios[:20, :] = 1.0  # kuzey yarısı orman
    ratios[0, 0] = np.nan
    grid = _grid(ratios)

    # Tam hücre sınırlarında 2 × 2 hücre: her biri tamamen içeride.
    exact = _square(28.012, 36.988, 0.001)
    assert sorted(grid.cells_within(exact)) == [(1.0, pytest.approx(1.0))] * 4
    # Hücreden ince şerit: kestiği hücreler, küçük paylarla.
    sliver = (
        "POLYGON((28.0101 36.9701,28.0104 36.9701,28.0104 36.9704,28.0101 36.9704,28.0101 36.9701))"
    )
    ((ratio, share),) = grid.cells_within(sliver)
    assert (ratio, share) == (0.0, pytest.approx(0.09))
    assert grid.cells_within(_square(30.0, 30.0, 0.001)) == []  # ızgara dışı
    assert grid.cells_within("POLYGON EMPTY") == []
    assert grid.cells_within(_square(WEST + 0.0005, NORTH - 0.0005, 0.0004)) == []  # NaN


def test_meter_measures_ring_edge_corridor_and_area() -> None:
    ratios = np.zeros((60, 60))
    ratios[:, 40:] = 0.8  # doğuda orman (28.040°'tan sonra)
    meter = ShapelyExposureMeterFactory().build(_grid(ratios))
    village = _square(28.035, 36.97, 0.002)  # orman sınırına ~300 m

    ring = meter.surrounding_forest_ratio(village, 1000)
    assert ring is not None
    assert 0.2 < ring < 0.5
    assert meter.forest_near_edge(village, 200, 0.5) is False
    assert meter.forest_near_edge(village, 600, 0.5) is True
    assert meter.forest_near_edge(_square(40.0, 40.0, 0.001), 200, 0.5) is None

    east = [Coordinate(28.035, 36.97), Coordinate(28.055, 36.97)]
    west = [Coordinate(28.035, 36.97), Coordinate(28.015, 36.97)]
    # 2 km'lik yolun son 1,5 km'si ormanda: 0,8 × 0,75 = 0,6 (koridor hücre sırasından ince).
    assert meter.corridor_forest_ratio(east, 5000, 100) == pytest.approx(0.6, abs=0.03)
    assert meter.corridor_forest_ratio(west, 5000, 100) == 0.0
    # Yalnızca ilk 400 m: ormana ulaşmaz.
    assert meter.corridor_forest_ratio(east, 400, 100) == 0.0
    assert meter.corridor_forest_ratio(east[:1], 5000, 100) is None
    assert meter.corridor_forest_ratio([east[0], east[0]], 5000, 100) is None

    # π·r² + çevre·r + alan: 78,54 + 2·(0,356 + 0,444)·5 + 0,16 ≈ 86,7 km² (yuvarlatılmış köşe).
    assert meter.buffer_area_km2(village, 5000) == pytest.approx(86.7, abs=0.3)


# -- yol birleştirme -------------------------------------------------------------------------


def test_stitch_orients_edges_outwards_from_the_settlement() -> None:
    # Kenarlar veritabanında rastgele yönlerde: (b→a), (b→c), (d→c).
    a, b, c, d = (0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0)
    assert stitch([[b, a], [b, c], [d, c]], origin=a) == [a, b, c, d]
    assert stitch([[a, b], [c, b]], origin=a) == [a, b, c]
    # Tek kenar: yerleşime yakın uçtan başlar.
    assert stitch([[b, a]], origin=(0.1, 0.0)) == [a, b]
    assert stitch([[a, b]], origin=(0.1, 0.0)) == [a, b]
    assert stitch([], origin=a) == []


# -- rapor ------------------------------------------------------------------------------------


def _report() -> FireReport:
    sites = [
        FireSite(1, "Orman", "Ula", Coordinate(28, 37), "A", 270, 1, 600, (), "v"),
        FireSite(2, "Açık", "Ula", Coordinate(28, 37), "A", None, 3, 900, (), "v"),
        FireSite(3, "Kopuk", "Ula", Coordinate(28, 37), "A", 50, None, None, (), "v"),
    ]
    records = [
        ExposureRecord(1, 0.62, True, True, 0.7, 1, 0, 0.45, 12, 0.13, None),
        ExposureRecord(2, 0.05, False, False, 0.0, 0, 3, None, 0, 0.0, None),
        ExposureRecord(3, 0.5, True, True, None, None, None, None, 3, 0.03, 4.5),
    ]
    summary = FireSummary(
        province="Muğla",
        settlements=3,
        forest_contact=2,
        scored=1,
        unscored_contact=1,
        by_class={"Yüksek": 1},
        single_exit=1,
        rescored_population=1,
        history_window=HistoryWindow(date(2016, 10, 30), date(2026, 10, 30)),
        history_data_end=date(2026, 1, 1),
        firms_products=("MODIS_SP",),
        burned_area_available=False,
        data_version="v9",
    )
    return FireReport(summary, sites, records, {1: RiskScore(61.25, "Yüksek", BREAKDOWN)})


def test_report_writer(tmp_path: Path) -> None:
    table, summary = CsvFireReportWriter(tmp_path).write(_report())

    with table.open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    assert [r["durum"] for r in rows] == [
        "puanlandı",
        "ormanla temaslı değil",
        "değerlendirilemedi",
    ]
    first = rows[0]
    assert (first["risk_puani"], first["risk_sinifi"], first["orman_orani_1km"]) == (
        "61.2",
        "Yüksek",
        "0.620",
    )
    assert (first["sinira_yakin_orman"], first["ormanli_cikis"], first["nufus"]) == (
        "E",
        "1",
        "270",
    )
    assert (rows[1]["nufus"], rows[1]["nufus_kapasite"], rows[2]["cikis_sayisi"]) == ("", "", "")
    assert rows[2]["yanmis_alan_ha"] == "4.5"
    content = json.loads(summary.read_text(encoding="utf-8"))
    assert content["gecmis_yangin_penceresi"] == ["2016-10-30", "2026-10-30"]
    assert (content["puanlanan"], content["effis_yanmis_alan"]) == (1, False)


def test_report_writer_reports_unwritable_folder(tmp_path: Path) -> None:
    blocker = tmp_path / "dosya"
    blocker.write_text("x")
    with pytest.raises(OutputWriteError, match="Rapor yazılamadı"):
        CsvFireReportWriter(blocker / "alt").write(_report())
