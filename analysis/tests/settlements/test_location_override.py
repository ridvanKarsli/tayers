"""Konum düzeltmeleri (D-076): yalnız eşleşmiş yerleşime, sınırlı kaymayla, kaynaklı."""

import math

import pytest

from tayers_analysis.settlements.domain.location_override import (
    LocationOverride,
    LocationOverrideError,
    apply_overrides,
)
from tayers_analysis.settlements.domain.settlement import (
    MatchStatus,
    OsmElement,
    OsmPlace,
    RegisteredSettlement,
    SettlementKind,
    SettlementMatch,
)
from tayers_analysis.shared.domain.geo import Coordinate

OLD = Coordinate(28.04161, 37.35454)
NEW = Coordinate(28.0640, 37.3670)


def match(code: str, place: bool = True) -> SettlementMatch:
    registered = RegisteredSettlement(
        code, 2025, "Muğla", "Yatağan", f"Köy{code}", SettlementKind.NEIGHBOURHOOD, 832
    )
    if not place:
        return SettlementMatch(registered, None, MatchStatus.UNMATCHED)
    return SettlementMatch(
        registered, OsmPlace(OsmElement.NODE, 1, "village", "Köy", OLD), MatchStatus.EXACT
    )


def override(
    code: str, at: Coordinate = NEW, kind: SettlementKind = SettlementKind.NEIGHBOURHOOD
) -> LocationOverride:
    return LocationOverride(code, kind, at, "Maden nedeniyle taşındı.", "Haber, 2011")


def test_distance_is_great_circle_meters() -> None:
    one_degree = Coordinate(28.0, 37.0).distance_m(Coordinate(28.0, 38.0))
    assert one_degree == pytest.approx(111_195, rel=1e-3)
    assert OLD.distance_m(OLD) == 0
    east = Coordinate(0.0, 60.0).distance_m(Coordinate(1.0, 60.0))
    assert east == pytest.approx(111_195 * math.cos(math.radians(60)), rel=1e-3)


def test_override_moves_only_the_matching_settlement() -> None:
    points, applied = apply_overrides([match("1"), match("2")], [override("1")], 10_000)

    assert points == {"mahalle:1": NEW}
    (only,) = applied
    assert only.original == OLD
    assert only.match.registered.tuik_code == "1"
    assert 2_300 < only.shift_m < 2_500  # ~2,4 km kuzeydoğu.


def test_overrides_of_other_provinces_are_ignored() -> None:
    points, applied = apply_overrides([match("1")], [override("999")], 10_000)

    assert (dict(points), applied) == ({}, ())


def test_override_of_an_unmatched_settlement_is_an_error() -> None:
    with pytest.raises(LocationOverrideError, match="eşleşmedi"):
        apply_overrides([match("1", place=False)], [override("1")], 10_000)


def test_shift_beyond_the_limit_is_an_error() -> None:
    far = Coordinate(28.5, 37.35454)  # ~40 km doğu: yazım hatası sayılır.
    with pytest.raises(LocationOverrideError, match="km kayıyor"):
        apply_overrides([match("1")], [override("1", far)], 10_000)


def test_two_overrides_for_one_settlement_are_an_error() -> None:
    with pytest.raises(LocationOverrideError, match="iki konum"):
        apply_overrides([match("1")], [override("1"), override("1")], 10_000)


@pytest.mark.parametrize(("reason", "source"), [("", "Haber"), ("Taşındı", " "), ("x", "")])
def test_reason_and_source_are_required(reason: str, source: str) -> None:
    with pytest.raises(ValueError, match="gerekçesi ve kaynağı"):
        LocationOverride("1", SettlementKind.VILLAGE, NEW, reason, source)


def test_blank_code_is_rejected() -> None:
    with pytest.raises(ValueError, match="TÜİK kodu"):
        LocationOverride(" ", SettlementKind.VILLAGE, NEW, "Taşındı.", "Haber")


def test_override_targets_the_kind_as_well_as_the_code() -> None:
    # Köy 1 ile mahalle 1 farklı yerlerdir (D-082): düzeltme yalnız mahalleye uygulanır.
    village = match("1")
    village = SettlementMatch(
        RegisteredSettlement("1", 2025, "Muğla", "Yatağan", "Köy1", SettlementKind.VILLAGE, 10),
        village.place,
        MatchStatus.EXACT,
    )

    points, applied = apply_overrides([village, match("1")], [override("1")], 10_000)

    assert points == {"mahalle:1": NEW}
    assert applied[0].match.registered.kind is SettlementKind.NEIGHBOURHOOD
