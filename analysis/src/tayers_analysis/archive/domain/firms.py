"""FIRMS dönemleri ve veri kapsamı (D-083).

FIRMS iki tür ürün sunar:

* **Standart (SP)**: doğrulanmış arşiv; sabit kaynak (sanayi) ayrımı yapan ``type`` sütunu vardır.
  2-3 ay gecikmeyle tamamlanır.
* **Hızlı (NRT)**: uydu geçişinden ~3 saat sonra yayımlanır; ``type`` sütunu yoktur.

Hangi tarihlerin hangi üründe bulunduğunu FIRMS'in "veri kapsamı" yanıtı söyler
(``data_availability``: ürün başına ilk ve son gün). Dönemler bu yanıttan hesaplanır; yıl ya da
tarih ayarlarda elle yazılmaz.

Dosya adları dönemi taşır: tamamlanmış dönem ``MODIS_SP_TUR_2025.csv`` (bir kez indirilir,
değişmez), süren dönem ``MODIS_SP_TUR_2026_partial.csv`` (her gün yenilenir). Dönem tamamlanınca
adı değiştiği için tam hali bir kez daha indirilir; yarım kopya o andan sonra kullanılmaz.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Final

AVAILABILITY_FILE_NAME: Final = "FIRMS_AVAILABILITY.csv"


PARTIAL_SUFFIX: Final = "_partial"


_CSV: Final = ".csv"


_AVAILABILITY_COLUMNS: Final = ("data_id", "min_date", "max_date")


_YEAR_DIGITS: Final = 4


_MONTH_LABEL_LENGTH: Final = 7  # YYYY-AA


@dataclass(frozen=True, slots=True)
class DateRange:
    """İki ucu dahil gün aralığı."""

    first: date
    last: date

    def __post_init__(self) -> None:
        if self.last < self.first:
            raise ValueError(f"Bitiş ({self.last}) başlangıçtan ({self.first}) önce olamaz.")


@dataclass(frozen=True, slots=True)
class FirmsAvailability:
    """FIRMS'in ürün başına sunduğu gün aralığı."""

    ranges: Mapping[str, DateRange]

    def of(self, product: str) -> DateRange | None:
        """Ürünün kapsamı; FIRMS ürünü listelemiyorsa ``None``."""
        return self.ranges.get(product)


def parse_availability(text: str) -> FirmsAvailability:
    """``data_availability`` CSV yanıtı (``data_id,min_date,max_date``).

    Beklenmeyen biçimde ``ValueError`` verir: kapsam bilinmeden dönem planlanamaz.
    """
    rows = csv.DictReader(io.StringIO(text.strip()))
    missing = [c for c in _AVAILABILITY_COLUMNS if c not in (rows.fieldnames or [])]
    if missing:
        first_line = text.strip().splitlines()[0][:120] if text.strip() else ""
        raise ValueError(f"FIRMS veri kapsamı beklenen biçimde değil: {first_line!r}")
    ranges: dict[str, DateRange] = {}
    for row in rows:
        product = (row["data_id"] or "").strip()
        if not product:
            continue
        ranges[product] = DateRange(
            date.fromisoformat(row["min_date"].strip()),
            date.fromisoformat(row["max_date"].strip()),
        )
    if not ranges:
        raise ValueError("FIRMS veri kapsamı boş döndü.")
    return FirmsAvailability(ranges)


@dataclass(frozen=True, slots=True)
class FirmsPeriod:
    """Bir ürünün tek dosyaya inen dönemi (SP'de yıl, NRT'de ay)."""

    product: str
    label: str  # "2025" ya da "2026-08"
    days: DateRange
    complete: bool

    def file_name(self, area_label: str) -> str:
        """``{ÜRÜN}_{ALAN}_{DÖNEM}[_partial].csv``."""
        suffix = "" if self.complete else PARTIAL_SUFFIX
        return f"{self.product}_{area_label}_{self.label}{suffix}{_CSV}"


def standard_periods(
    product: str, first_year: int, available: DateRange | None
) -> list[FirmsPeriod]:
    """SP ürününün yıllık dönemleri: ``first_year``'dan FIRMS'in son gününe kadar."""
    if available is None:
        return []
    periods = []
    for year in range(max(first_year, available.first.year), available.last.year + 1):
        year_end = date(year, 12, 31)
        periods.append(
            FirmsPeriod(
                product,
                str(year),
                DateRange(max(date(year, 1, 1), available.first), min(year_end, available.last)),
                complete=available.last >= year_end,
            )
        )
    return periods


def near_real_time_periods(
    product: str, standard_last: date | None, available: DateRange | None
) -> list[FirmsPeriod]:
    """NRT ürününün aylık dönemleri; yalnızca SP'nin bittiği günden sonrasını içeren aylar.

    Ay dosyası her zaman ayın başından başlar (FIRMS'in sunduğu ilk günle sınırlı): dosyanın içeriği
    SP'nin o gün nerede bittiğine bağlı değildir. SP sonrasına kırpma yüklemede yapılır.
    """
    if available is None:
        return []
    start = available.first
    if standard_last is not None:
        start = max(start, standard_last + timedelta(days=1))
    if start > available.last:
        return []
    periods = []
    for month_start in _months(start, available.last):
        month_end = _month_end(month_start)
        periods.append(
            FirmsPeriod(
                product,
                f"{month_start.year:04d}-{month_start.month:02d}",
                DateRange(max(month_start, available.first), min(month_end, available.last)),
                complete=available.last >= month_end,
            )
        )
    return periods


def _months(first: date, last: date) -> Iterator[date]:
    current = first.replace(day=1)
    while current <= last:
        yield current
        current = (current.replace(day=28) + timedelta(days=4)).replace(day=1)


def _month_end(month_start: date) -> date:
    return (month_start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def chunks(days: DateRange, day_range: int) -> Iterator[tuple[date, int]]:
    """Aralığı en fazla ``day_range`` günlük, aralık dışına taşmayan parçalara böler."""
    current = days.first
    while current <= days.last:
        count = min(day_range, (days.last - current).days + 1)
        yield current, count
        current += timedelta(days=count)


@dataclass(frozen=True, slots=True)
class ArchivedPeriod:
    """Arşivdeki bir FIRMS dosyasının adından çözülen dönem."""

    label: str
    complete: bool


def parse_period(file_name: str, product: str, area_label: str) -> ArchivedPeriod | None:
    """Dosya adı bu ürün ve alana ait bir dönemse çözer; değilse ``None``."""
    prefix = f"{product}_{area_label}_"
    if not (file_name.startswith(prefix) and file_name.lower().endswith(_CSV)):
        return None
    label = file_name[len(prefix) : -len(_CSV)]
    complete = not label.endswith(PARTIAL_SUFFIX)
    if not complete:
        label = label[: -len(PARTIAL_SUFFIX)]
    if not _is_period_label(label):
        return None
    return ArchivedPeriod(label, complete)


def _is_period_label(label: str) -> bool:
    if len(label) == _YEAR_DIGITS:
        return label.isdigit()
    return (
        len(label) == _MONTH_LABEL_LENGTH
        and label[:4].isdigit()
        and label[4] == "-"
        and label[5:].isdigit()
    )


def current_periods[T](found: Sequence[tuple[ArchivedPeriod, T]]) -> list[tuple[str, T]]:
    """Her dönem için tek dosya: tamamlanmış kopya varsa yarım kopya yok sayılır (döneme göre)."""
    chosen: dict[str, tuple[ArchivedPeriod, T]] = {}
    for period, item in found:
        previous = chosen.get(period.label)
        if previous is None or (period.complete and not previous[0].complete):
            chosen[period.label] = (period, item)
    return [(label, chosen[label][1]) for label in sorted(chosen)]
