"""Yangın modülünün saf kuralları: temas, çıkışlar, geçmiş penceresi, tahliye risk puanı."""

from datetime import date

import pytest

from tayers_analysis.fire.domain.exposure import ContactRule, classify_exits
from tayers_analysis.fire.domain.history import HistoryWindow
from tayers_analysis.fire.domain.risk import RiskBand, RiskInputs, RiskModel, RiskPoints

BANDS = [
    RiskBand("Düşük", 0, 20),
    RiskBand("Orta", 20, 40),
    RiskBand("Yüksek", 40, 65),
    RiskBand("Çok yüksek", 65, 100),
]
POINTS = RiskPoints(
    exit_count_points={0: 55, 1: 45, 2: 28, 3: 15, 4: 7},
    exit_forest_max=25,
    capacity_deficit=10,
    surroundings_max=5,
    history_max=5,
    history_saturation_count=30,
)
MODEL = RiskModel(POINTS, BANDS)


def inputs(  # noqa: PLR0913 - test verisi
    settlement_id: int,
    *,
    exits: int = 2,
    exit_ratio: float | None = 0.2,
    deficit: bool | None = False,
    contact: float | None = 0.4,
    fires: int | None = 3,
) -> RiskInputs:
    return RiskInputs(settlement_id, exits, exit_ratio, deficit, contact, fires)


# -- temas ve çıkışlar -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ratio", "near_edge", "expected"),
    [
        (0.30, False, True),  # eşik dahil
        (0.29, False, False),
        (0.05, True, True),  # sınıra yakın orman tek başına yeter
        (None, None, False),  # veri yok: temas kanıtı değil
        (None, True, True),
    ],
)
def test_forest_contact_rule(ratio: float | None, near_edge: bool | None, expected: bool) -> None:
    assert ContactRule(0.30).is_contact(ratio, near_edge) is expected


def test_contact_rule_rejects_invalid_ratio() -> None:
    with pytest.raises(ValueError, match="min_ratio"):
        ContactRule(1.5)


def test_exits_split_into_forested_and_open_and_best_is_least_forested() -> None:
    result = classify_exits([0.8, 0.1, None, 0.3], forested_min_ratio=0.3)

    assert (result.forest_exits, result.non_forest_exits) == (2, 2)  # veri yok = ormanlı değil
    assert result.best_ratio == 0.1
    assert not result.single_forested_exit


def test_single_forested_exit() -> None:
    assert classify_exits([0.9], 0.3).single_forested_exit
    assert not classify_exits([0.1], 0.3).single_forested_exit
    no_exit = classify_exits([], 0.3)
    assert (no_exit.best_ratio, no_exit.forest_exits, no_exit.non_forest_exits) == (None, 0, 0)
    with pytest.raises(ValueError, match="forested_min_ratio"):
        classify_exits([0.5], -0.1)


# -- geçmiş penceresi -------------------------------------------------------------------------


def test_history_window_is_years_before_cutoff_excluding_cutoff_day() -> None:
    window = HistoryWindow.before(date(2021, 7, 28), 10)

    assert (window.start, window.end) == (date(2011, 7, 28), date(2021, 7, 28))
    assert window.covered_until(date(2026, 1, 1)) == date(2021, 7, 28)
    assert window.covered_until(date(2020, 1, 1)) == date(2020, 1, 1)


def test_history_window_handles_leap_day_and_rejects_invalid_ranges() -> None:
    assert HistoryWindow.before(date(2024, 2, 29), 1).start == date(2023, 2, 28)
    with pytest.raises(ValueError, match="years"):
        HistoryWindow.before(date(2024, 1, 1), 0)
    with pytest.raises(ValueError, match="başlangıcı"):
        HistoryWindow(date(2024, 1, 2), date(2024, 1, 1))


# -- tahliye risk puanı -----------------------------------------------------------------------


def test_score_is_the_sum_of_blocks_and_is_explained() -> None:
    # Datça Mesudiye'ye benzer: tek çıkış, %90 orman, hane açığı, çevre %89 orman, 20 tespit.
    score = MODEL.score(inputs(1, exits=1, exit_ratio=0.9, deficit=True, contact=0.89, fires=20))

    assert score.breakdown.as_dict() == {
        "exits": 45.0,
        "exit_forest": 22.5,
        "capacity": 10.0,
        "surroundings": 4.45,
        "history": 3.33,
    }
    assert score.score == 85.28
    assert score.risk_class == "Çok yüksek"


def test_many_clear_exits_are_low_risk_whatever_the_history() -> None:
    score = MODEL.score(inputs(1, exits=10, exit_ratio=0.05, deficit=False, contact=0.4, fires=200))

    assert score.breakdown.exits == 0.0
    assert score.breakdown.history == 5.0  # doyum
    assert score.score == 8.25
    assert score.risk_class == "Düşük"


def test_single_exit_is_always_at_least_high_even_on_a_clear_road() -> None:
    calm = MODEL.score(inputs(1, exits=1, exit_ratio=0.0, deficit=False, contact=0.0, fires=0))

    assert calm.score == 45.0
    assert calm.risk_class == "Yüksek"


def test_no_exit_counts_the_route_block_as_fully_forested() -> None:
    stranded = MODEL.score(inputs(1, exits=0, exit_ratio=None, deficit=None, contact=0.0, fires=0))

    assert stranded.breakdown.exits == 55.0
    assert stranded.breakdown.exit_forest == 25.0
    assert stranded.breakdown.capacity is None
    assert stranded.risk_class == "Çok yüksek"


def test_more_exits_never_score_higher_all_else_equal() -> None:
    scores = [MODEL.score(inputs(n, exits=n)).score for n in range(0, 8)]

    assert scores == sorted(scores, reverse=True)
    assert scores[5] == scores[6] == scores[7]  # 5 ve üstü aynı


def test_unknown_blocks_count_zero_and_are_marked() -> None:
    score = MODEL.score(inputs(1, exits=3, exit_ratio=None, deficit=None, contact=None, fires=None))

    assert score.breakdown.as_dict() == {
        "exits": 15.0,
        "exit_forest": None,
        "capacity": None,
        "surroundings": None,
        "history": None,
    }
    assert score.score == 15.0


def test_scores_are_independent_of_other_settlements() -> None:
    alone = MODEL.score_all([inputs(1)])[1]
    crowd = MODEL.score_all([inputs(1), *(inputs(n, exits=0) for n in range(2, 50))])[1]

    assert alone == crowd


def test_class_is_derived_from_the_stored_rounded_score() -> None:
    # Bloklar iki ondalıkla yuvarlanır; toplam kayan nokta hatası taşısa da sınıf saklanan
    # puandan türetilir (ör. 28 + 7,25 + 0 + 4,75 + 0 = 40,0 → "Yüksek", 39,99… değil).
    for ratio in (0.29, 0.3, 0.31):
        for contact in (0.94, 0.95, 0.96):
            score = MODEL.score(inputs(1, exits=2, exit_ratio=ratio, contact=contact, fires=0))
            assert score.score == round(score.breakdown.total(), 2)
            assert score.risk_class == MODEL.band_of(score.score)
    on_edge = MODEL.score(inputs(1, exits=2, exit_ratio=0.29, contact=0.95, fires=0))
    assert (on_edge.score, on_edge.risk_class) == (40.0, "Yüksek")


def test_band_edges() -> None:
    assert MODEL.band_of(0) == "Düşük"
    assert MODEL.band_of(20) == "Orta"
    assert MODEL.band_of(40) == "Yüksek"
    assert MODEL.band_of(100) == "Çok yüksek"
    with pytest.raises(ValueError, match="0-100"):
        MODEL.band_of(101)


def test_model_validation() -> None:
    with pytest.raises(ValueError, match="toplamı 100"):
        RiskPoints({0: 50, 1: 40}, 25, 10, 5, 5, 30)
    with pytest.raises(ValueError, match="azalmalı"):
        RiskPoints({0: 40, 1: 55}, 25, 10, 5, 5, 30)
    with pytest.raises(ValueError, match="negatif"):
        RiskPoints({0: 55}, -25, 10, 5, 5, 30)
    with pytest.raises(ValueError, match="en az 1"):
        RiskPoints({0: 55}, 25, 10, 5, 5, 0)
    with pytest.raises(ValueError, match="boşluksuz"):
        RiskModel(POINTS, [RiskBand("A", 0, 40), RiskBand("B", 50, 100)])
    with pytest.raises(ValueError, match="En az bir"):
        RiskModel(POINTS, [])
    with pytest.raises(ValueError, match="bir kez"):
        MODEL.score_all([inputs(1), inputs(1)])
    with pytest.raises(ValueError, match="negatif"):
        inputs(1, exits=-1)
    with pytest.raises(ValueError, match="0 ile 1"):
        inputs(1, exit_ratio=1.5)
    with pytest.raises(ValueError, match="negatif"):
        inputs(1, fires=-1)
