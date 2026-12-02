"""Yangın modülü depoları: GERÇEK şemayla (V1 + V2, PostGIS)."""

from collections.abc import Mapping, Sequence
from datetime import date

import psycopg
import pytest

from tayers_analysis.access.infrastructure.access_store import PostgresAccessStore
from tayers_analysis.fire.application.ports import (
    ExposureBatch,
    ExposureRecord,
    FireDetection,
    FireState,
)
from tayers_analysis.fire.domain.history import HistoryWindow
from tayers_analysis.fire.domain.risk import RiskBreakdown, RiskInputs, RiskScore
from tayers_analysis.fire.domain.series import ProductSpan
from tayers_analysis.fire.infrastructure.fire_store import PostgresFireStore
from tayers_analysis.fire.infrastructure.history_store import PostgresFireHistoryStore
from tayers_analysis.shared.application.errors import PublishHeldError
from tayers_analysis.shared.domain.geo import Coordinate
from tests.integration.conftest import TEST_DSN
from tests.integration.test_access_store import _results, _seed

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(TEST_DSN is None, reason="TAYERS_TEST_DB_DSN tanımlı değil"),
]

BREAKDOWN = RiskBreakdown(45.0, 10.0, 0.0, 3.0, 0.5)
WINDOW = HistoryWindow(date(2016, 1, 1), date(2026, 1, 1))


def _with_access(dsn: str) -> int:
    (settlement_id,) = _seed(dsn)
    PostgresAccessStore(dsn).replace_results(_results(settlement_id))
    return settlement_id


def record(settlement_id: int, *, contact: bool = True) -> ExposureRecord:
    return ExposureRecord(
        settlement_id, 0.6, True, contact, 0.4, 1, 0, 0.45, 3, 0.02, None, (0.4, None)
    )


def test_sites_carry_core_engine_results_and_outward_exit_paths(schema_dsn: str) -> None:
    settlement_id = _with_access(schema_dsn)
    store = PostgresFireStore(schema_dsn)

    (site,) = store.sites("Muğla", path_length_m=5000)

    assert (site.settlement_id, site.name, site.district) == (settlement_id, "Akçaalan", "Bodrum")
    assert (site.population, site.node_disjoint_exits, site.bottleneck_capacity_vph) == (
        270,
        1,
        200,
    )
    assert site.access_data_version == "v1"
    (path,) = site.exit_paths
    assert path == (
        Coordinate(28.1, 37.1),
        Coordinate(28.2, 37.1),
        Coordinate(28.25, 37.12),
        Coordinate(28.3, 37.1),
    )
    # Koridor 500 m: ikinci kenar (900 m sonra başlar) okunmaz.
    (short,) = store.sites("Muğla", path_length_m=500)[0].exit_paths
    assert short == (Coordinate(28.1, 37.1), Coordinate(28.2, 37.1))
    assert store.sites("Aydın", 5000) == []


def test_exposures_are_replaced_and_rescored_in_one_transaction(schema_dsn: str) -> None:
    settlement_id = _with_access(schema_dsn)
    store = PostgresFireStore(schema_dsn)
    batch = ExposureBatch("Muğla", [record(settlement_id)], date(2026, 10, 30), "d1", "c1")
    seen: list[list[RiskInputs]] = []

    def scorer(inputs: Sequence[RiskInputs]) -> dict[int, RiskScore]:
        seen.append(list(inputs))
        return {i.settlement_id: RiskScore(61.5, "Yüksek", BREAKDOWN) for i in inputs}

    store.save_and_rescore(batch, scorer)
    result = store.save_and_rescore(batch, scorer)  # yeniden çalıştırma: yine tek satır

    assert result.ranking_population == 1
    (inputs,) = seen[-1]
    assert (inputs.settlement_id, inputs.exits, inputs.exit_forest_ratio) == (settlement_id, 1, 0.4)
    assert inputs.capacity_deficit is True  # çekirdek motor sonucundan (Cova)
    assert (inputs.forest_contact_ratio, inputs.fire_history_count) == (0.6, 3)
    with psycopg.connect(schema_dsn) as connection:
        rows = connection.execute(
            "SELECT risk_score, risk_class, history_cutoff, forest_exits, non_forest_exits, "
            "exit_forest_ratios, risk_components FROM fire_exposure"
        ).fetchall()
    assert rows == [(61.5, "Yüksek", date(2026, 10, 30), 1, 0, [0.4, None], BREAKDOWN.as_dict())]


def test_failed_scoring_leaves_previous_results_untouched(schema_dsn: str) -> None:
    settlement_id = _with_access(schema_dsn)
    store = PostgresFireStore(schema_dsn)
    store.save_and_rescore(
        ExposureBatch("Muğla", [record(settlement_id)], date(2026, 10, 30), "d1", "c1"),
        lambda inputs: {i.settlement_id: RiskScore(40.0, "Orta", BREAKDOWN) for i in inputs},
    )

    def broken(inputs: Sequence[RiskInputs]) -> dict[int, RiskScore]:
        raise RuntimeError("puanlama hatası")

    with pytest.raises(RuntimeError):
        store.save_and_rescore(
            ExposureBatch("Muğla", [record(settlement_id)], date(2026, 11, 1), "d2", "c1"), broken
        )
    with psycopg.connect(schema_dsn) as connection:
        row = connection.execute("SELECT data_version, risk_score FROM fire_exposure").fetchone()
    assert row == ("d1", 40.0)


def test_settlements_without_forest_contact_are_not_ranked(schema_dsn: str) -> None:
    settlement_id = _with_access(schema_dsn)
    store = PostgresFireStore(schema_dsn)
    result = store.save_and_rescore(
        ExposureBatch(
            "Muğla", [record(settlement_id, contact=False)], date(2026, 10, 30), "d1", "c1"
        ),
        lambda inputs: {},
    )

    assert result.ranking_population == 0
    with (
        psycopg.connect(schema_dsn) as connection,
        pytest.raises(psycopg.errors.CheckViolation, match="ck_fire_scored_only_with_contact"),
    ):
        connection.execute(
            "UPDATE fire_exposure SET risk_score = 10, risk_class = 'Düşük', "
            "risk_components = '{\"exits\": 10}'"
        )


def test_history_counts_detections_by_distance_window_and_product(schema_dsn: str) -> None:
    settlement_id = _with_access(schema_dsn)
    history = PostgresFireHistoryStore(schema_dsn)
    near = Coordinate(28.15, 37.09)  # alanın ~1 km güneyi
    far = Coordinate(28.15, 36.9)  # ~22 km
    written = history.replace_firms(
        "MODIS_SP",
        [
            FireDetection(date(2021, 7, 28), near),
            FireDetection(date(2021, 7, 29), near),
            FireDetection(date(2015, 7, 1), near),  # pencere dışı
            FireDetection(date(2021, 7, 28), far),
        ],
    )
    history.replace_firms("VIIRS_SNPP_SP", [FireDetection(date(2021, 7, 28), near)])

    assert written == 4
    assert history.loaded_range(["MODIS_SP"]) == (date(2015, 7, 1), date(2021, 7, 29))
    assert history.loaded_range(["VIIRS_NOAA20_SP"]) is None
    modis = [ProductSpan("MODIS_SP", None, None)]
    assert history.detections_near("Muğla", 5000, WINDOW, modis) == {settlement_id: 2}
    both = [*modis, ProductSpan("VIIRS_SNPP_SP", None, None)]
    assert history.detections_near("Muğla", 5000, WINDOW, both) == {settlement_id: 3}
    assert history.detections_near("Muğla", 500, WINDOW, modis) == {settlement_id: 0}
    # Seri: MODIS 29 Temmuz'dan itibaren VIIRS'e devreder; 28 Temmuz'u MODIS sayar.
    handover = [
        ProductSpan("MODIS_SP", None, date(2021, 7, 29)),
        ProductSpan("VIIRS_SNPP_SP", date(2021, 7, 29), None),
    ]
    assert history.detections_near("Muğla", 5000, WINDOW, handover) == {settlement_id: 1}

    history.replace_firms("MODIS_SP", [])  # ürün yeniden yüklendi
    assert history.detections_near("Muğla", 5000, WINDOW, modis) == {settlement_id: 0}


def test_burned_area_is_none_until_effis_is_loaded(schema_dsn: str) -> None:
    settlement_id = _with_access(schema_dsn)
    history = PostgresFireHistoryStore(schema_dsn)

    assert history.burned_area_near("Muğla", 5000, WINDOW) is None

    with psycopg.connect(schema_dsn) as connection:
        connection.execute(
            "INSERT INTO historical_fires (source, date, geom, area_ha) VALUES "
            "('effis', '2021-07-28', ST_GeomFromText('POLYGON((28.14 37.08, 28.16 37.08, "
            "28.16 37.09, 28.14 37.08))', 4326), 120.5)"
        )
    assert history.burned_area_near("Muğla", 5000, WINDOW) == {settlement_id: 120.5}


def test_review_failure_rolls_back_and_keeps_the_published_result(schema_dsn: str) -> None:
    settlement_id = _with_access(schema_dsn)
    store = PostgresFireStore(schema_dsn)
    store.save_and_rescore(
        ExposureBatch("Muğla", [record(settlement_id)], date(2026, 10, 30), "d1", "c1"),
        lambda inputs: {i.settlement_id: RiskScore(40.0, "Orta", BREAKDOWN) for i in inputs},
    )
    seen: list[tuple[dict[int, str], dict[int, str]]] = []

    def review(previous: Mapping[int, str], current: Mapping[int, str]) -> None:
        seen.append((dict(previous), dict(current)))
        raise PublishHeldError(["çok değişti"])

    with pytest.raises(PublishHeldError):
        store.save_and_rescore(
            ExposureBatch("Muğla", [record(settlement_id)], date(2026, 10, 31), "d2", "c1"),
            lambda inputs: {
                i.settlement_id: RiskScore(80.0, "Çok yüksek", BREAKDOWN) for i in inputs
            },
            review,
        )

    assert seen == [({settlement_id: "Orta"}, {settlement_id: "Çok yüksek"})]
    with psycopg.connect(schema_dsn) as connection:
        row = connection.execute("SELECT data_version, risk_class FROM fire_exposure").fetchone()
    assert row == ("d1", "Orta")


def test_state_reports_versions_and_settlements_without_fire_results(schema_dsn: str) -> None:
    settlement_id = _with_access(schema_dsn)
    store = PostgresFireStore(schema_dsn)

    assert store.computed_provinces() == ["Muğla"]
    assert store.state("Muğla") == FireState(frozenset({"v1"}), frozenset(), 1)
    store.save_and_rescore(
        ExposureBatch("Muğla", [record(settlement_id)], date(2026, 10, 30), "d1", "c1"),
        lambda inputs: {},
    )
    assert store.state("Muğla") == FireState(
        frozenset({"v1"}), frozenset({("d1", "c1", date(2026, 10, 30))}), 0
    )
    assert store.state("Aydın") == FireState(frozenset(), frozenset(), 0)


def test_history_load_version_and_minimum_count(schema_dsn: str) -> None:
    history = PostgresFireHistoryStore(schema_dsn)
    point = Coordinate(28.15, 37.09)

    assert history.loaded_version() is None
    history.replace_firms("MODIS_SP", [FireDetection(date(2021, 7, 28), point)] * 3)
    history.record_version("s1", 3)
    history.record_version("s2", 3)  # yeniden yükleme kaydı günceller

    assert history.count("MODIS_SP") == 3
    assert history.loaded_version() == "s2"
    with pytest.raises(PublishHeldError, match="MODIS_SP"):
        history.replace_firms("MODIS_SP", [FireDetection(date(2021, 7, 28), point)], minimum=3)
    assert history.count("MODIS_SP") == 3  # geri alındı
