"""FIRMS dönemleri ve veri kapsamı (D-083): yıllar ve aylar ayardan değil FIRMS'in yanıtından."""

from datetime import date, timedelta

import pytest

from tayers_analysis.archive.domain.firms import (
    ArchivedPeriod,
    DateRange,
    chunks,
    current_periods,
    near_real_time_periods,
    parse_availability,
    parse_period,
    standard_periods,
)


def test_parses_availability_by_column_name() -> None:
    availability = parse_availability(
        "data_id,min_date,max_date\nMODIS_NRT,2026-08-01,2026-10-30\nMODIS_SP,2000-11-01,2026-07-31\n"
    )

    assert availability.of("MODIS_SP") == DateRange(date(2000, 11, 1), date(2026, 7, 31))
    assert availability.of("VIIRS_NOAA21_SP") is None


@pytest.mark.parametrize("text", ["Invalid MAP_KEY.", "", "data_id,min_date,max_date\n"])
def test_rejects_unexpected_availability(text: str) -> None:
    with pytest.raises(ValueError, match="veri kapsamı"):
        parse_availability(text)


def test_standard_years_follow_the_last_available_day() -> None:
    periods = standard_periods("MODIS_SP", 2024, DateRange(date(2000, 11, 1), date(2026, 7, 31)))

    assert [(p.label, p.complete, p.days.last) for p in periods] == [
        ("2024", True, date(2024, 12, 31)),
        ("2025", True, date(2025, 12, 31)),
        ("2026", False, date(2026, 7, 31)),
    ]
    assert periods[-1].file_name("TUR") == "MODIS_SP_TUR_2026_partial.csv"
    assert periods[0].file_name("TUR") == "MODIS_SP_TUR_2024.csv"


def test_standard_years_start_no_earlier_than_the_product() -> None:
    periods = standard_periods(
        "VIIRS_SNPP_SP", 2011, DateRange(date(2012, 1, 20), date(2012, 12, 31))
    )

    assert [(p.label, p.days.first, p.complete) for p in periods] == [
        ("2012", date(2012, 1, 20), True)
    ]


def test_unlisted_product_has_no_periods() -> None:
    assert standard_periods("MODIS_SP", 2011, None) == []
    assert near_real_time_periods("MODIS_NRT", None, None) == []


def test_near_real_time_months_cover_only_after_the_standard_archive() -> None:
    periods = near_real_time_periods(
        "MODIS_NRT", date(2026, 7, 31), DateRange(date(2026, 1, 1), date(2026, 10, 30))
    )

    assert [(p.label, p.complete) for p in periods] == [
        ("2026-08", True),
        ("2026-09", True),
        ("2026-10", False),
    ]
    assert periods[0].days == DateRange(date(2026, 8, 1), date(2026, 8, 31))
    assert periods[-1].days.last == date(2026, 10, 30)
    assert periods[-1].file_name("TUR") == "MODIS_NRT_TUR_2026-10_partial.csv"


def test_near_real_time_month_starts_at_month_start_even_when_standard_ends_mid_month() -> None:
    periods = near_real_time_periods(
        "MODIS_NRT", date(2026, 7, 15), DateRange(date(2026, 1, 1), date(2026, 7, 31))
    )

    assert [(p.label, p.days.first, p.complete) for p in periods] == [
        ("2026-07", date(2026, 7, 1), True)
    ]


def test_no_near_real_time_months_when_standard_is_up_to_date() -> None:
    assert (
        near_real_time_periods(
            "MODIS_NRT", date(2026, 10, 30), DateRange(date(2026, 1, 1), date(2026, 10, 30))
        )
        == []
    )


def test_months_cross_the_year_boundary() -> None:
    periods = near_real_time_periods(
        "MODIS_NRT", date(2025, 11, 30), DateRange(date(2025, 1, 1), date(2026, 1, 5))
    )

    assert [p.label for p in periods] == ["2025-12", "2026-01"]


@pytest.mark.parametrize(
    ("first", "last", "count"),
    [(date(2021, 1, 1), date(2021, 12, 31), 73), (date(2024, 1, 1), date(2024, 12, 31), 74)],
)
def test_chunks_cover_every_day_exactly_once(first: date, last: date, count: int) -> None:
    parts = list(chunks(DateRange(first, last), 5))

    covered = [start.toordinal() + i for start, n in parts for i in range(n)]
    assert len(covered) == len(set(covered)) == (last - first).days + 1
    assert len(parts) == count
    assert parts[-1][0] + timedelta(days=parts[-1][1] - 1) == last


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("MODIS_SP_TUR_2025.csv", ArchivedPeriod("2025", True)),
        ("MODIS_SP_TUR_2026_partial.csv", ArchivedPeriod("2026", False)),
        ("MODIS_NRT_TUR_2026-09.csv", ArchivedPeriod("2026-09", True)),
        ("MODIS_SP_MUG_2025.csv", None),  # Başka alan.
        ("MODIS_SP_TUR_20x5.csv", None),
        ("MODIS_SP_TUR_2026-9.csv", None),
        ("FIRMS_AVAILABILITY.csv", None),
    ],
)
def test_parses_period_from_file_name(name: str, expected: ArchivedPeriod | None) -> None:
    product = "MODIS_NRT" if "NRT" in name else "MODIS_SP"

    assert parse_period(name, product, "TUR") == expected


def test_complete_copy_supersedes_the_partial_one() -> None:
    found = [
        (ArchivedPeriod("2026", False), "yarım"),
        (ArchivedPeriod("2025", True), "2025"),
        (ArchivedPeriod("2026", True), "tam"),
    ]

    assert current_periods(found) == [("2025", "2025"), ("2026", "tam")]
    assert current_periods(found[:2]) == [("2025", "2025"), ("2026", "yarım")]


def test_date_range_must_be_ordered() -> None:
    with pytest.raises(ValueError, match="önce"):
        DateRange(date(2026, 2, 1), date(2026, 1, 1))
