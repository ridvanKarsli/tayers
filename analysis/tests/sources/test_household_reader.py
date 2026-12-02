"""TÜİK "İllere Göre Ortalama Hanehalkı Büyüklüğü" (.xlsx) okuyucusu (D-091).

Dosya biçimi Veri Portalı'nın gerçek dışa aktarımından (DF_ADNKS_T25, 2026-10-31) alınmıştır:
başlık satırları, ``Zaman`` satırında yıllar, ``İkamet edilen yer`` ve ``Türkiye`` satırları,
ardından iller; hücrelerde sondaki boşluklar.
"""

from pathlib import Path

import openpyxl
import pytest

from tayers_analysis.shared.application.errors import InputDataError
from tayers_analysis.sources.domain.households import HouseholdSize
from tayers_analysis.sources.infrastructure.household_reader import TuikHouseholdXlsxReader


def workbook(
    path: Path, provinces: int = 81, years: tuple[str, ...] = ("2024  ", "2025  ")
) -> Path:
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["İllere Göre Ortalama Hanehalkı Büyüklüğü  "])
    sheet.append(["Gözlem Sıklığı: Yıllık  "])
    sheet.append([])
    sheet.append(["Zaman  ", *years])
    sheet.append(["İkamet edilen yer  ", "  "])
    sheet.append(["Türkiye  ", 3.11, 3.08])
    sheet.append(["Muğla  ", 2.7157, 2.7043])
    sheet.append(["Şırnak  ", 4.8469, None])  # eksik hücre atlanır
    for index in range(provinces - 2):
        sheet.append([f"İl {index}  ", 3.0, 3.0])
    book.save(path)
    return path


def test_reads_every_province_and_year_without_the_country_total(tmp_path: Path) -> None:
    sizes = TuikHouseholdXlsxReader().read(workbook(tmp_path / "hh.xlsx"))

    assert HouseholdSize(2025, "Muğla", 2.7043) in sizes
    assert HouseholdSize(2024, "Şırnak", 4.8469) in sizes
    assert not any(s.province == "Şırnak" and s.year == 2025 for s in sizes)
    assert not any(s.province == "Türkiye" for s in sizes)
    assert len({s.province for s in sizes}) == 81


def test_incomplete_or_changed_tables_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(InputDataError, match="80 il"):
        TuikHouseholdXlsxReader().read(workbook(tmp_path / "eksik.xlsx", provinces=80))
    with pytest.raises(InputDataError, match="Zaman"):
        TuikHouseholdXlsxReader().read(workbook(tmp_path / "yilsiz.xlsx", years=("a", "b")))
    (tmp_path / "bozuk.xlsx").write_text("değil")
    with pytest.raises(InputDataError, match="okunamadı"):
        TuikHouseholdXlsxReader().read(tmp_path / "bozuk.xlsx")


def test_household_size_must_be_positive() -> None:
    with pytest.raises(ValueError, match="pozitif"):
        HouseholdSize(2025, "Muğla", 0)
