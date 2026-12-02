"""Yerleşim domain'i: ad normalleştirme, Levenshtein, eşleştirici, kırsallık ve kabul."""

import itertools
import math
import random
from dataclasses import dataclass

import pytest

from tayers_analysis.settlements.domain.matching import (
    MatchingRules,
    MatchingSummary,
    SettlementMatcher,
    _hungarian,
    is_rural,
    review_sample,
)
from tayers_analysis.settlements.domain.settlement import (
    MatchStatus,
    OsmElement,
    OsmPlace,
    RegisteredSettlement,
    SettlementKind,
    SettlementMatch,
)
from tayers_analysis.shared.domain.geo import BoundingBox, Coordinate
from tayers_analysis.shared.domain.naming import (
    levenshtein,
    name_qualifier,
    normalize_settlement_name,
    qualifier_words,
    settlement_name_keys,
)

# -- yardımcılar -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Box:
    """Dikdörtgen ilçe; ``margin`` derece kadar arama payı."""

    west: float
    east: float
    margin: float = 0.1

    def contains(self, point: Coordinate) -> bool:
        return self.west <= point.lon <= self.east and 0 <= point.lat <= 1

    def is_near(self, point: Coordinate) -> bool:
        m = self.margin
        return self.west - m <= point.lon <= self.east + m and -m <= point.lat <= 1 + m


DISTRICTS = {"Bodrum": Box(0, 1), "Milas": Box(1, 2)}
RULES = MatchingRules(
    max_name_distance=2,
    place_types=("village", "hamlet", "neighbourhood", "isolated_dwelling"),
    hamlet_types=frozenset({"hamlet", "isolated_dwelling"}),
)
RURAL = frozenset({"village", "hamlet", "isolated_dwelling"})


def unit(
    code: str,
    name: str,
    district: str = "Bodrum",
    kind: SettlementKind = SettlementKind.NEIGHBOURHOOD,
    population: int = 100,
) -> RegisteredSettlement:
    return RegisteredSettlement(code, 2025, "Muğla", district, name, kind, population)


def place(
    osm_id: int,
    *names: str,
    lon: float = 0.5,
    lat: float = 0.5,
    kind: str = "village",
    element: OsmElement = OsmElement.NODE,
) -> OsmPlace:
    first, *aliases = names or ("",)
    return OsmPlace(element, osm_id, kind, first, Coordinate(lon, lat), tuple(aliases))


def match(units: list[RegisteredSettlement], places: list[OsmPlace]) -> dict[str, SettlementMatch]:
    result = SettlementMatcher(RULES).match(units, places, DISTRICTS)
    return {m.registered.tuik_code: m for m in result.matches}


# -- ad normalleştirme ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Akçaalan Mah.", "akçaalan"),
        ("AKÇAALAN MAHALLESİ", "akçaalan"),
        ("IŞIKLI Köyü", "ışıklı"),  # Türkçe I → ı, İ → i
        ("Beşeylül (Merkez)", "beşeylül"),
        ("Kâzım Karabekir", "kazım karabekir"),
        ("Hacı-Ömer'ler", "hacı ömer ler"),
        ("Ortaköy", "ortaköy"),  # Kelime içindeki "köy" atılmaz.
        ("Mah.", ""),
    ],
)
def test_normalize_settlement_name(raw: str, expected: str) -> None:
    assert normalize_settlement_name(raw) == expected


def test_name_keys() -> None:
    assert settlement_name_keys("Yeni Köy") == {"yeni", "yeniköy"}
    assert settlement_name_keys("Akçaalan Mah.") == {"akçaalan", "akçaalanmah"}
    assert settlement_name_keys("Mah.") == frozenset()


@pytest.mark.parametrize(
    ("a", "b", "distance"),
    [("pınar", "pinar", 1), ("kurucuova", "kurucaova", 1), ("abc", "abc", 0), ("", "ab", 2)],
)
def test_levenshtein_within_limit(a: str, b: str, distance: int) -> None:
    assert levenshtein(a, b, limit=2) == distance


def test_levenshtein_stops_at_limit_plus_one() -> None:
    assert levenshtein("hüsamlar", "hasanlar", limit=1) == 2
    assert levenshtein("a", "abcdef", limit=2) == 3
    assert levenshtein("abcdef", "uvwxyz", limit=2) == 3
    with pytest.raises(ValueError, match="negatif"):
        levenshtein("a", "b", limit=-1)


# -- değer nesneleri ------------------------------------------------------------------------


def test_value_objects_reject_invalid_data() -> None:
    with pytest.raises(ValueError, match="boylam"):
        Coordinate(181, 0)
    with pytest.raises(ValueError, match="enlem"):
        Coordinate(0, 91)
    with pytest.raises(ValueError, match="rakam"):
        unit("A1", "x")
    with pytest.raises(ValueError, match="negatif"):
        unit("1", "x", population=-1)
    with pytest.raises(ValueError, match="boş"):
        unit("1", "")
    with pytest.raises(ValueError, match="pozitif"):
        place(0, "x")
    with pytest.raises(ValueError, match="Adı olmayan"):
        place(1)
    with pytest.raises(ValueError, match="yeri olmaz"):
        SettlementMatch(unit("1", "x"), None, MatchStatus.EXACT)


def test_way_ids_are_negative_so_they_never_collide_with_nodes() -> None:
    assert place(7, "x").osm_id == 7
    assert place(7, "x", element=OsmElement.WAY).osm_id == -7
    assert place(7, "Ana ad", "Eski ad").label == "Ana ad"
    assert place(7, "Ana ad", "Eski ad").aliases == ("Eski ad",)


def test_rules_validate_their_invariants() -> None:
    with pytest.raises(ValueError, match="negatif"):
        MatchingRules(-1, ("village",), frozenset())
    with pytest.raises(ValueError, match="En az bir"):
        MatchingRules(1, (), frozenset())
    with pytest.raises(ValueError, match="Mezra"):
        MatchingRules(1, ("village",), frozenset({"hamlet"}))


def test_bounding_box_expansion_never_narrower_than_requested() -> None:
    box = BoundingBox(27.0, 36.0, 29.0, 37.0).expanded_by_km(30)

    assert box.min_lat == pytest.approx(36.0 - 30 / 111.32)
    # 37° enleminde 30 km boylamda ~0,337°; daha dar olamaz.
    assert 27.0 - box.min_lon == pytest.approx(30 / (111.32 * math.cos(math.radians(37))))
    assert BoundingBox(-179.9, -89.9, 179.9, 89.9).expanded_by_km(50).max_lat == 90
    with pytest.raises(ValueError, match="negatif"):
        box.expanded_by_km(-1)


# -- eşleştirme -----------------------------------------------------------------------------


def test_exact_name_inside_district_is_exact() -> None:
    result = match([unit("1", "Akçaalan")], [place(10, "AKÇAALAN MAHALLESİ")])

    assert result["1"].status is MatchStatus.EXACT
    assert result["1"].place is not None
    assert result["1"].place.element_id == 10
    assert result["1"].name_distance == 0


def test_village_and_neighbourhood_with_the_same_code_are_matched_separately() -> None:
    # TÜİK köy ve mahalle kodlarını ayrı numaralandırır (D-082); 187 ilde aynı il içinde çakışır.
    village = unit("675", "Akdurak", kind=SettlementKind.VILLAGE)
    neighbourhood = unit("675", "Yunusemre", kind=SettlementKind.NEIGHBOURHOOD)

    result = SettlementMatcher(RULES).match(
        [village, neighbourhood],
        [place(10, "Akdurak", lon=0.2), place(11, "Yunusemre", lon=0.8)],
        DISTRICTS,
    )

    by_key = {m.registered.key: m for m in result.matches}
    assert set(by_key) == {"köy:675", "mahalle:675"}
    assert by_key["köy:675"].place is not None
    assert by_key["köy:675"].place.element_id == 10
    assert by_key["mahalle:675"].place is not None
    assert by_key["mahalle:675"].place.element_id == 11


def test_exact_name_outside_district_is_downgraded_to_fuzzy() -> None:
    # Bodrum'un sınırı 0..1; nokta 1.05'te: arama payında ama ilçe dışında (Milas'ta).
    result = match([unit("1", "Sınırköy")], [place(10, "Sınırköy", lon=1.05)])

    assert result["1"].status is MatchStatus.FUZZY
    assert result["1"].outside_district


def test_candidate_inside_district_is_preferred_over_one_outside() -> None:
    result = match([unit("1", "Yaka")], [place(1, "Yaka", lon=1.05), place(2, "Yaka", lon=0.5)])

    assert result["1"].status is MatchStatus.EXACT
    assert result["1"].place is not None
    assert result["1"].place.element_id == 2
    assert result["1"].alternatives == 0  # Dışarıdaki aday eşit derecede iyi değil.


def test_two_same_named_places_in_the_district_make_the_match_fuzzy_for_review() -> None:
    # Yatağan'da "Yeni Mahalle" (köyde) ile kasabadaki "Yeni" aynı anahtarı verir.
    result = match(
        [unit("1", "Yeni")],
        [place(5, "Yeni Mahalle", kind="neighbourhood"), place(9, "Yeni", kind="neighbourhood")],
    )

    assert result["1"].status is MatchStatus.FUZZY
    assert result["1"].alternatives == 1
    assert result["1"].name_distance == 0
    assert result["1"].place is not None
    assert result["1"].place.element_id == 9  # Yazımı birebir aynı olan tercih edilir.


def test_places_far_outside_the_district_are_not_candidates() -> None:
    result = match([unit("1", "Uzak")], [place(10, "Uzak", lon=1.5)])

    assert result["1"].status is MatchStatus.UNMATCHED


def test_match_through_an_alias_only_is_fuzzy_so_it_gets_reviewed() -> None:
    result = match([unit("1", "Eskiad")], [place(10, "Yeniad", "Eskiad")])

    assert result["1"].status is MatchStatus.FUZZY
    assert result["1"].via_alias
    assert result["1"].name_distance == 0


def test_primary_name_beats_an_alias_of_another_place() -> None:
    result = match([unit("1", "Yaka")], [place(10, "Başka", "Yaka"), place(11, "Yaka")])

    assert result["1"].status is MatchStatus.EXACT
    assert result["1"].place is not None
    assert result["1"].place.element_id == 11


def test_record_inside_its_district_wins_against_neighbour_reaching_across_border() -> None:
    # Bodrum'da "Yeşilyurt" yok; Milas'taki Yeşilyurt Bodrum'un arama payında (lon 1.05).
    # Alfabetik olarak önce gelen Bodrum kaydı onu Milas'tan alamaz.
    result = match(
        [unit("1", "Yeşilyurt", "Bodrum"), unit("2", "Yeşilyurt", "Milas")],
        [place(10, "Yeşilyurt", lon=1.05)],
    )

    assert result["2"].status is MatchStatus.EXACT
    assert result["1"].status is MatchStatus.UNMATCHED


def test_fuzzy_assignment_prefers_the_closer_name_across_records() -> None:
    # "Kurucaova" yerine 1 harf yakın "Kurucuova" kaydı, 2 harf uzak "Kuruceovas" kaydına yenilmez.
    result = match(
        [unit("1", "Kuruceovas"), unit("2", "Kurucuova")],
        [place(10, "Kurucaova")],
    )

    assert result["2"].status is MatchStatus.FUZZY
    assert result["2"].name_distance == 1
    assert result["1"].status is MatchStatus.UNMATCHED


@pytest.mark.parametrize(
    ("registered", "osm"),
    [
        ("Yeni Köy", "Yeniköy"),
        ("Kazım Karabekir", "Kazımkarabekir"),
        ("C\u0327aml\u0131ko\u0308y", "Çamlıköy"),  # Ayrık yazılmış Unicode (NFD).
    ],
)
def test_spacing_and_unicode_form_do_not_prevent_exact_match(registered: str, osm: str) -> None:
    assert match([unit("1", registered)], [place(10, osm)])["1"].status is MatchStatus.EXACT


def test_fuzzy_match_within_levenshtein_limit() -> None:
    result = match([unit("1", "Pinar")], [place(10, "Pınar")])

    assert result["1"].status is MatchStatus.FUZZY
    assert result["1"].name_distance == 1


def test_names_beyond_the_limit_are_unmatched() -> None:
    result = match([unit("1", "Hüsamlar")], [place(10, "Hasanlarköy")])

    assert result["1"].status is MatchStatus.UNMATCHED


def test_closest_fuzzy_name_wins_and_ties_are_counted() -> None:
    result = match(
        [unit("1", "Kurucaova")],
        [place(10, "Kurucuova"), place(11, "Kuruceova"), place(12, "Kurucuovas")],
    )

    chosen = result["1"]
    assert chosen.place is not None
    assert chosen.place.element_id == 10  # Eşit mesafede küçük kimlik (belirlenimci).
    assert chosen.alternatives == 1


def test_a_place_is_given_to_one_record_only() -> None:
    result = match(
        [unit("1", "Cumhuriyet"), unit("2", "Cumhuriyet")],
        [place(10, "Cumhuriyet")],
    )

    statuses = {code: m.status for code, m in result.items()}
    assert sorted(statuses.values()) == [MatchStatus.EXACT, MatchStatus.UNMATCHED]


def test_exact_matches_are_made_before_fuzzy_ones() -> None:
    # "Pınar" kaydı "Pinar" kaydından önce sıralanmasa bile Pınar yerini birebir alır.
    result = match(
        [unit("1", "Pinar"), unit("2", "Pınar")],
        [place(10, "Pınar")],
    )

    assert result["2"].status is MatchStatus.EXACT
    assert result["1"].status is MatchStatus.UNMATCHED


def test_village_is_preferred_over_hamlet_with_same_name() -> None:
    result = match([unit("1", "Çamlık")], [place(5, "Çamlık", kind="hamlet"), place(9, "Çamlık")])

    assert result["1"].place is not None
    assert result["1"].place.place_type == "village"


def test_place_types_outside_rules_are_ignored() -> None:
    result = match([unit("1", "Burun")], [place(10, "Burun", kind="locality")])

    assert result["1"].status is MatchStatus.UNMATCHED


def test_unmatched_hamlets_and_other_places_are_reported_separately() -> None:
    result = SettlementMatcher(RULES).match(
        [unit("1", "Köy")],
        [
            place(1, "Mezra", kind="hamlet"),
            place(2, "Tekev", kind="isolated_dwelling", lon=1.5),
            place(3, "Site", kind="neighbourhood"),
            place(4, "Başka il", lon=5),
        ],
        DISTRICTS,
    )

    assert [(h.place.label, h.district) for h in result.hamlets] == [
        ("Mezra", "Bodrum"),
        ("Tekev", "Milas"),
    ]
    assert [u.place.label for u in result.unused_places] == ["Site"]


def test_unknown_district_is_an_error() -> None:
    with pytest.raises(ValueError, match="Datça"):
        SettlementMatcher(RULES).match([unit("1", "x", district="Datça")], [], DISTRICTS)


def test_matching_is_deterministic_regardless_of_input_order() -> None:
    units = [unit(str(i), f"Köy{i}") for i in range(1, 6)]
    places = [place(i, f"Köy{i}") for i in range(1, 6)] + [place(99, "Köy1")]

    first = SettlementMatcher(RULES).match(units, places, DISTRICTS)
    second = SettlementMatcher(RULES).match(units[::-1], places[::-1], DISTRICTS)

    assert first == second


# -- kırsallık, özet ve örneklem ------------------------------------------------------------


def test_rurality() -> None:
    village = SettlementMatch(
        unit("1", "a", kind=SettlementKind.VILLAGE),
        place(1, "a", kind="neighbourhood"),
        MatchStatus.EXACT,
    )
    former_village = SettlementMatch(unit("2", "b"), place(2, "b"), MatchStatus.EXACT)
    urban = SettlementMatch(unit("3", "c"), place(3, "c", kind="neighbourhood"), MatchStatus.EXACT)
    unknown = SettlementMatch(unit("4", "d"), None, MatchStatus.UNMATCHED)

    assert is_rural(village, RURAL)
    assert is_rural(former_village, RURAL)
    assert not is_rural(urban, RURAL)
    assert not is_rural(unknown, RURAL)


def test_summary_counts_unmatched_records_as_rural_to_stay_conservative() -> None:
    matches = [
        SettlementMatch(unit("1", "a"), place(1, "a"), MatchStatus.EXACT),
        SettlementMatch(unit("2", "b"), place(2, "b"), MatchStatus.FUZZY, 1),
        SettlementMatch(unit("3", "c"), place(3, "c", kind="neighbourhood"), MatchStatus.EXACT),
        SettlementMatch(unit("4", "d"), None, MatchStatus.UNMATCHED),
    ]

    summary = MatchingSummary.of(matches, RURAL)

    assert (summary.total, summary.exact, summary.fuzzy, summary.unmatched) == (4, 2, 1, 1)
    assert (summary.rural_total, summary.rural_matched) == (3, 2)
    assert summary.rural_match_rate == pytest.approx(2 / 3)
    assert summary.meets(0.6)
    assert not summary.meets(0.9)
    assert not MatchingSummary.of([], RURAL).meets(0.0)
    assert MatchingSummary.of([], RURAL).rural_match_rate == 0.0


def test_unmatched_town_neighbourhoods_do_not_count_where_villages_exist() -> None:
    """D-096: büyükşehir olmayan ilde kırsal birim köydür; ilçe merkezi mahallesi paydada değil."""
    matches = [
        SettlementMatch(
            unit("1", "a", kind=SettlementKind.VILLAGE), place(1, "a"), MatchStatus.EXACT
        ),
        SettlementMatch(unit("2", "b", kind=SettlementKind.VILLAGE), None, MatchStatus.UNMATCHED),
        SettlementMatch(unit("3", "Cumhuriyet"), None, MatchStatus.UNMATCHED),
        SettlementMatch(unit("4", "Hürriyet"), None, MatchStatus.UNMATCHED),
    ]

    summary = MatchingSummary.of(matches, RURAL)

    assert (summary.rural_total, summary.rural_matched) == (2, 1)
    assert summary.unmatched == 3


def test_review_sample_is_reproducible_and_limited_to_fuzzy_matches() -> None:
    fuzzy = [
        SettlementMatch(unit(str(i), "x"), place(i, "x"), MatchStatus.FUZZY, 1)
        for i in range(1, 30)
    ]
    exact = [SettlementMatch(unit("100", "y"), place(100, "y"), MatchStatus.EXACT)]

    first = review_sample(fuzzy + exact, size=10, seed=7)
    again = review_sample(exact + fuzzy, size=10, seed=7)

    assert first == again
    assert len(first) == 10
    assert all(m.status is MatchStatus.FUZZY for m in first)
    assert review_sample(fuzzy[:3], size=10, seed=7) == fuzzy[:3]


# -- en iyi atama ve niteleyici (D-055) ------------------------------------------------------


def test_assignment_maximises_matches_across_districts() -> None:
    # Milas'ta iki "Çamlıca" adayı var; biri sınırda, Bodrum'un arama payında (lon 1.05).
    # Bodrum'un tek adayı o sınırdaki yer. Açgözlü atama Milas'a sınırdakini verip Bodrum'u
    # eşleşmesiz bırakıyordu; en iyi atama ikisini de eşleştirir.
    result = match(
        [unit("1", "Çamlıca", "Bodrum"), unit("2", "Çamlıca", "Milas")],
        [place(10, "Çamlıca", lon=1.05), place(20, "Çamlıca", lon=1.9)],
    )

    assert result["1"].place is not None
    assert result["1"].place.element_id == 10
    assert result["1"].status is MatchStatus.FUZZY  # ilçe dışında
    assert result["2"].place is not None
    assert result["2"].place.element_id == 20
    assert result["2"].status is MatchStatus.EXACT  # öbür aday başka kayda verildi


def test_qualifier_in_osm_names_resolves_same_named_places() -> None:
    # TÜİK: "Yeniköy" (merkez) ve "Yeniköy (Yerkesik)". OSM: biri "Yeniköy Merkez" diye de anılıyor.
    result = match(
        [unit("1", "Yeniköy"), unit("2", "Yeniköy (Yerkesik)")],
        [
            place(5, "Yeniköy", "Küçükbelen", lon=0.2),
            place(9, "Yeniköy", "Yeniköy Merkez", lon=0.8),
        ],
    )

    assert result["1"].place is not None
    assert result["1"].place.element_id == 9
    assert result["2"].place is not None
    assert result["2"].place.element_id == 5
    assert result["1"].status is result["2"].status is MatchStatus.EXACT


def test_matching_qualifier_wins_and_conflicting_one_loses() -> None:
    result = match(
        [unit("1", "Tepecik (Karaova)")],
        [
            place(5, "Tepecik", "Merkez Bucağı Tepecik", lon=0.2),
            place(9, "Tepecik", "Karaova Bucağı Tepecik", lon=0.8),
        ],
    )

    assert result["1"].place is not None
    assert result["1"].place.element_id == 9
    assert result["1"].alternatives == 0


def test_place_named_in_the_qualifier_breaks_ties_by_distance() -> None:
    result = match(
        [unit("1", "Yeniköy (Yerkesik)")],
        [
            place(3, "Yerkesik", lon=0.1),
            place(5, "Yeniköy", lon=0.2),
            place(9, "Yeniköy", lon=0.9),
        ],
    )

    assert result["1"].place is not None
    assert result["1"].place.element_id == 5
    # İki aday da niteleyici bilgisi taşımıyor: seçim yakınlığa dayalı, yine elle kontrol edilmeli.
    assert result["1"].status is MatchStatus.FUZZY
    assert result["1"].alternatives == 1


def test_name_qualifier_helpers() -> None:
    assert name_qualifier("Yeniköy (Karaova)") == {"karaova"}
    assert name_qualifier("Beşeylül (Merkez Bucağı)") == {"merkez"}
    assert name_qualifier("Yeniköy") == frozenset()
    base = settlement_name_keys("Yeniköy")
    assert qualifier_words("Karaova Bucağı Yeniköy", base) == {"karaova"}
    assert qualifier_words("Merkez Yeniköy", base) == {"merkez"}
    assert qualifier_words("Ceditköy", base) == frozenset()  # temel adı içermeyen takma ad
    assert qualifier_words("Yeni Köy Karaova", settlement_name_keys("Yeni Köy")) == {"karaova"}


@pytest.mark.parametrize("seed", range(30))
def test_hungarian_matches_brute_force(seed: int) -> None:
    rng = random.Random(seed)
    rows, cols = rng.randint(1, 4), rng.randint(4, 6)
    costs = [[float(rng.randint(0, 9)) for _ in range(cols)] for _ in range(rows)]

    assignment = _hungarian(costs)

    assert len(set(assignment)) == rows
    best = min(
        sum(costs[r][c] for r, c in enumerate(perm))
        for perm in itertools.permutations(range(cols), rows)
    )
    assert sum(costs[r][c] for r, c in enumerate(assignment)) == best
