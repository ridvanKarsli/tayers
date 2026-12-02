"""Sınır adlarının TÜİK adlarına çevrilmesi (D-081)."""

import pytest

from tayers_analysis.sources.domain.boundaries import BoundaryLevel, BoundaryRecord
from tayers_analysis.sources.domain.naming import CENTRAL_DISTRICT, BoundaryNaming

WKT = "MULTIPOLYGON (((0 0, 1 0, 1 1, 0 1, 0 0)))"


def district(province: str, name: str) -> BoundaryRecord:
    return BoundaryRecord(BoundaryLevel.DISTRICT, province, name, WKT)


def province(name: str) -> BoundaryRecord:
    return BoundaryRecord(BoundaryLevel.PROVINCE, name, name, WKT)


@pytest.mark.parametrize(
    ("geo", "expected"),
    [
        ("Adıyaman merkez", CENTRAL_DISTRICT),
        ("Adıyaman Merkez", CENTRAL_DISTRICT),
        ("Adıyaman (merkez)", CENTRAL_DISTRICT),  # Parantez atılır: "adıyaman".
        ("Adıyaman (Merkez İlçe)", CENTRAL_DISTRICT),
        ("Adıyaman merkezi", CENTRAL_DISTRICT),
        ("ADIYAMAN", CENTRAL_DISTRICT),
        ("Besni", "Besni"),
        ("Adıyamanlı", "Adıyamanlı"),
    ],
)
def test_central_district_spellings_become_merkez(geo: str, expected: str) -> None:
    (record,) = BoundaryNaming().canonical([district("Adıyaman", geo)])

    assert record.name == expected


def test_aliases_translate_provinces_then_districts() -> None:
    naming = BoundaryNaming(
        provinces={"Hakkâri": "Hakkari"},
        districts={("Antalya", "İbradi"): "İbradı", ("Hakkari", "Çukurca köyü"): "Çukurca"},
    )

    records = naming.canonical(
        [
            province("Hakkâri"),
            district("Hakkâri", "Hakkari merkez"),
            district("Hakkâri", "Çukurca köyü"),
            district("Antalya", "İbradi"),
        ]
    )

    assert [(r.level, r.province, r.name) for r in records] == [
        (BoundaryLevel.PROVINCE, "Hakkari", "Hakkari"),
        (BoundaryLevel.DISTRICT, "Hakkari", CENTRAL_DISTRICT),
        (BoundaryLevel.DISTRICT, "Hakkari", "Çukurca"),
        (BoundaryLevel.DISTRICT, "Antalya", "İbradı"),
    ]


def test_translation_collisions_are_rejected() -> None:
    with pytest.raises(ValueError, match="iki kez"):
        BoundaryNaming().canonical([district("Rize", "Rize merkezi"), district("Rize", "Rize")])


def test_fingerprint_changes_with_the_aliases() -> None:
    empty = BoundaryNaming().fingerprint()
    one = BoundaryNaming(districts={("Antalya", "İbradi"): "İbradı"}).fingerprint()

    assert empty.startswith("adlar:")
    assert empty != one
    assert one == BoundaryNaming(districts={("Antalya", "İbradi"): "İbradı"}).fingerprint()
