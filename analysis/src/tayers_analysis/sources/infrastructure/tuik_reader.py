"""TÜİK MEDAS "Belediye, köy ve mahalle nüfusları" tablosunun (.xls) okuyucusu.

MEDAS'ın dışa aktardığı pivot tablo üç sütunludur: yıl (yalnızca grubun ilk satırında), birim
etiketi ve nüfus. Etiket biçimleri:

* Köy:     ``Adıyaman(Besni/Akdurak Köy.)-675``
* Mahalle: ``Muğla(Bodrum/Bodrum Bel./Akçaalan Mah.)-197797``

Ad parantez içerebilir (``Beşeylül (Merkez) Mah.``); bu yüzden etiket sondan çözülür.
Tanınmayan bir satır sessizce atlanmaz: dosya biçimi değişmişse hata verilir.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

import xlrd
from xlrd.compdoc import CompDocError

from tayers_analysis.shared.application.errors import InputDataError
from tayers_analysis.sources.domain.tuik import RegisteredSettlement, SettlementKind

_LABEL: Final = re.compile(r"^(?P<province>[^(]+)\((?P<body>.+)\)-(?P<code>\d+)$")


_KIND_SUFFIXES: Final = {" Köy.": SettlementKind.VILLAGE, " Mah.": SettlementKind.NEIGHBOURHOOD}


_YEAR: Final = re.compile(r"^\d{4}$")


_HEADER_ROWS_MAX: Final = 20


_COLUMNS: Final = 3


class AdnksXlsReader:
    """``RegisteredSettlementSource`` portunun .xls uygulaması."""

    def read(self, path: Path) -> list[RegisteredSettlement]:
        """Dosyadaki tüm köy/mahalle kayıtları."""
        try:
            sheet = xlrd.open_workbook(str(path)).sheet_by_index(0)
        except (OSError, xlrd.XLRDError, CompDocError, ValueError, IndexError) as error:
            raise InputDataError(f"TÜİK dosyası açılamadı ({path.name}): {error}") from error
        if sheet.ncols != _COLUMNS:
            raise InputDataError(
                f"{path.name}: {_COLUMNS} sütun (yıl, birim, toplam nüfus) bekleniyordu, "
                f"{sheet.ncols} var. MEDAS'ta kırılım ekleyip erkek/kadın ayrı alındıysa tabloyu "
                "yalnızca toplam nüfusla yeniden indirin."
            )

        records: list[RegisteredSettlement] = []
        year: int | None = None
        for row in range(sheet.nrows):
            year_cell, label_cell, value_cell = (sheet.cell_value(row, c) for c in range(_COLUMNS))
            year_text = _text(year_cell)
            if _YEAR.match(year_text):
                year = int(year_text)
            label = str(label_cell).strip()
            if not label:
                continue
            if not _LABEL.match(label):
                if records or row > _HEADER_ROWS_MAX:
                    raise InputDataError(
                        f"{path.name}, satır {row + 1}: tanınmayan etiket {label!r}"
                    )
                continue  # Başlık satırları ("Satırlar", "Sütunlar", ölçüm adı).
            if year is None:
                raise InputDataError(f"{path.name}, satır {row + 1}: yıl bilgisi yok.")
            records.append(_parse(label, value_cell, year, f"{path.name}, satır {row + 1}"))
        if not records:
            raise InputDataError(f"{path.name}: köy/mahalle satırı bulunamadı.")
        return records


def _parse(label: str, value: object, year: int, where: str) -> RegisteredSettlement:
    match = _LABEL.match(label)
    if match is None:  # pragma: no cover - çağıran önceden denetler.
        raise InputDataError(f"{where}: tanınmayan etiket {label!r}")
    parts = match["body"].split("/")
    last = parts[-1]
    kind = next((k for suffix, k in _KIND_SUFFIXES.items() if last.endswith(suffix)), None)
    if kind is None or len(parts) not in (2, 3):
        raise InputDataError(f"{where}: köy ya da mahalle etiketi değil: {label!r}")
    name = last.removesuffix(" Köy.").removesuffix(" Mah.").strip()
    try:
        population = int(float(str(value)))
        return RegisteredSettlement(
            tuik_code=match["code"],
            year=year,
            province=match["province"].strip(),
            district=parts[0].strip(),
            name=name,
            kind=kind,
            population=population,
        )
    except ValueError as error:
        raise InputDataError(f"{where}: {error}") from error


def _text(cell: object) -> str:
    """Yıl hücresi metin ya da sayı (2025.0) olabilir."""
    if isinstance(cell, float) and cell.is_integer():
        return str(int(cell))
    return str(cell).strip()
