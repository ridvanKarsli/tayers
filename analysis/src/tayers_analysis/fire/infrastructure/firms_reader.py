"""``FirmsFileReader`` portu: arşivdeki FIRMS CSV dosyaları (MODIS ve VIIRS; SP ve NRT).

Sütunlar başlıktan adla bulunur (ürünler arasında sütun sırası farklıdır). ``type`` sütunu yalnızca
standart (SP) ürünlerde vardır: 0 = bitki örtüsü yangını, 1 = volkan, 2 = sabit kaynak (sanayi),
3 = deniz üstü. Hızlı (NRT) üründe yoktur; okuyucu türü ``None`` döndürür, ayrımı kullanım
senaryosu yapar (D-083).
"""

from __future__ import annotations

import csv
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Final

from tayers_analysis.archive.domain.firms import FirmsAvailability, parse_availability
from tayers_analysis.fire.application.ports import FirmsReading
from tayers_analysis.shared.application.errors import InputDataError
from tayers_analysis.shared.domain.geo import Coordinate

_REQUIRED: Final = ("latitude", "longitude", "acq_date")


_KIND: Final = "type"


class CsvFirmsReader:
    """FIRMS CSV okuyucusu (akış halinde; dosya belleğe alınmaz)."""

    def read(self, path: Path) -> Iterator[FirmsReading]:
        """Dosyanın satırları."""
        try:
            with path.open(encoding="utf-8", newline="") as handle:
                rows = csv.DictReader(handle)
                columns = rows.fieldnames or []
                missing = [c for c in _REQUIRED if c not in columns]
                if missing:
                    raise InputDataError(
                        f"FIRMS dosyasında sütun eksik ({path.name}): {', '.join(missing)}."
                    )
                has_kind = _KIND in columns
                for line, row in enumerate(rows, start=2):
                    yield _reading(row, has_kind, path, line)
        except OSError as error:
            raise InputDataError(f"FIRMS dosyası okunamadı ({path.name}): {error}") from error

    def availability(self, path: Path) -> FirmsAvailability:
        """Arşivlenmiş ``data_availability`` yanıtı."""
        try:
            return parse_availability(path.read_text(encoding="utf-8"))
        except OSError as error:
            raise InputDataError(f"FIRMS veri kapsamı okunamadı ({path.name}): {error}") from error
        except ValueError as error:
            raise InputDataError(f"{path.name}: {error}") from error


def _reading(row: dict[str, str], has_kind: bool, path: Path, line: int) -> FirmsReading:
    try:
        return FirmsReading(
            date.fromisoformat(row["acq_date"].strip()),
            Coordinate(float(row["longitude"]), float(row["latitude"])),
            int(row[_KIND]) if has_kind else None,
        )
    except (ValueError, TypeError, AttributeError) as error:
        raise InputDataError(
            f"FIRMS dosyasında bozuk satır ({path.name}:{line}): {error}"
        ) from error
