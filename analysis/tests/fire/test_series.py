"""Uydu serisi (D-088): uydular toplanmaz, her biri sıradakinin ilk gününe kadar sayılır."""

from datetime import date

from tayers_analysis.fire.domain.series import ProductSpan, active_product, series_spans

NRT = {"VIIRS_SNPP_SP": "VIIRS_SNPP_NRT", "VIIRS_NOAA20_SP": "VIIRS_NOAA20_NRT"}
SERIES = ["VIIRS_SNPP_SP", "VIIRS_NOAA20_SP"]


def test_each_satellite_counts_until_the_next_one_starts() -> None:
    first = {"VIIRS_SNPP_SP": date(2012, 1, 20), "VIIRS_NOAA20_SP": date(2018, 4, 1)}

    spans = series_spans(SERIES, NRT.get, first.get)

    handover = date(2018, 4, 1)
    assert spans == [
        ProductSpan("VIIRS_SNPP_SP", None, handover),
        ProductSpan("VIIRS_SNPP_NRT", None, handover),
        ProductSpan("VIIRS_NOAA20_SP", handover, None),
        ProductSpan("VIIRS_NOAA20_NRT", handover, None),
    ]
    assert active_product(SERIES, first.get) == "VIIRS_NOAA20_SP"
    assert spans[0].label() == "VIIRS_SNPP_SP[-..2018-04-01)"


def test_series_continues_with_the_old_satellite_until_the_new_one_is_loaded() -> None:
    first = {"VIIRS_SNPP_SP": date(2012, 1, 20)}

    spans = series_spans(SERIES, NRT.get, first.get)

    assert spans == [
        ProductSpan("VIIRS_SNPP_SP", None, None),
        ProductSpan("VIIRS_SNPP_NRT", None, None),
    ]
    assert active_product(SERIES, first.get) == "VIIRS_SNPP_SP"
    assert active_product(SERIES, {}.get) is None
