"""TÜİK Veri Portalı "İllere Göre Ortalama Hanehalkı Büyüklüğü" tablosunun (.xlsx) okuyucusu.

Veri Portalı'nın dışa aktardığı tablo (``DF_ADNKS_T25``): üstte başlık satırları, ``Zaman``
satırında yıllar (sütun başlıkları), ``İkamet edilen yer`` satırından sonra ``Türkiye`` ve 81 il;
hücreler ortalama hanehalkı büyüklüğü. Hücrelerde sondaki boşluklar vardır. Biçim değişmişse
(yıl satırı ya da il bulunamazsa) sessizce atlanmaz, hata verilir.
"""

from __future__ import annotations

import warnings
import zipfile
from pathlib import Path
from typing import Final

import openpyxl

from tayers_analysis.shared.application.errors import InputDataError
from tayers_analysis.sources.domain.households import HouseholdSize

_YEARS_LABEL: Final = "Zaman"


_COUNTRY: Final = "Türkiye"


_MIN_PROVINCES: Final = 81


class TuikHouseholdXlsxReader:
    """``HouseholdFileReader`` portu."""

    def read(self, path: Path) -> list[HouseholdSize]:
        """Bütün iller ve yıllar."""
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # "Workbook contains no default style"
                workbook = openpyxl.load_workbook(path, data_only=True)
        except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
            raise InputDataError(f"Hanehalkı tablosu okunamadı ({path.name}): {error}") from error
        rows = [list(row) for row in workbook.active.iter_rows(values_only=True)]
        years = _years(rows, path)
        sizes: list[HouseholdSize] = []
        for row in rows:
            name = _text(row[0] if row else None)
            if not name or name == _COUNTRY or not _has_values(row, years):
                continue
            for column, year in years.items():
                value = row[column] if column < len(row) else None
                if isinstance(value, int | float) and value > 0:
                    sizes.append(HouseholdSize(year, name, float(value)))
        provinces = {size.province for size in sizes}
        if len(provinces) < _MIN_PROVINCES:
            raise InputDataError(
                f"Hanehalkı tablosunda {len(provinces)} il var, 81 bekleniyordu ({path.name})."
            )
        return sizes


def _years(rows: list[list[object]], path: Path) -> dict[int, int]:
    """Sütun → yıl, ``Zaman`` satırından."""
    for row in rows:
        if row and _text(row[0]) == _YEARS_LABEL:
            years = {
                column: int(text)
                for column, cell in enumerate(row[1:], start=1)
                if (text := _text(cell)).isdigit()
            }
            if years:
                return years
    raise InputDataError(f"Hanehalkı tablosunda yıl satırı ('Zaman') yok ({path.name}).")


def _has_values(row: list[object], years: dict[int, int]) -> bool:
    return any(isinstance(row[column], int | float) for column in years if column < len(row))


def _text(cell: object) -> str:
    return "" if cell is None else str(cell).strip()
