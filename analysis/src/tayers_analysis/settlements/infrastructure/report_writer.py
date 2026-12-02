"""Eşleştirme raporlarını ``reports/`` klasörüne yazar.

* ``unmatched_{il}.csv``: OSM'de karşılığı bulunamayan TÜİK kayıtları (Şartname Bölüm 7.1).
* ``fuzzy_review_{il}.csv``: Elle kontrol için bulanık eşleşme örneklemi; ``dogru_mu`` sütunu
  doldurulur (E/H). Kabul: hata oranı %5'in altında. Yeniden çalıştırmada, aynı TÜİK kaydı aynı
  OSM yerine eşleşmeye devam ediyorsa önceden girilen ``dogru_mu`` ve ``not`` korunur; eşleşme
  değiştiyse eski cevap geçersizdir ve boş bırakılır.
* ``unmatched_osm_{il}.csv``: TÜİK'te karşılığı olmayan köy/mahalle türündeki OSM yerleri.
* ``urban_{il}.csv``: Kentsel sayılan (OSM'de semt/mahalle olarak işaretli) mahalleler; eski
  köy olup yanlış etiketlenmiş olanlar elle ayıklanabilsin diye.
* ``matching_{il}.json``: Sayımlar, kabul durumu ve kullanılan girdi dosyalarının özetleri.

CSV dosyaları Excel'in Türkçe ayarlarında doğrudan açılsın diye ``;`` ayraçlı ve UTF-8 BOM'ludur.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Final

from tayers_analysis.settlements.application.ports import MatchingReport
from tayers_analysis.settlements.domain.settlement import OsmElement, OsmPlace, SettlementMatch
from tayers_analysis.shared.application.errors import OutputWriteError
from tayers_analysis.shared.infrastructure.report_files import province_slug

_OSM_URL: Final = "https://www.openstreetmap.org"


class CsvMatchingReportWriter:
    """``MatchingReportWriter`` portunun CSV/JSON uygulaması."""

    def __init__(self, reports_dir: Path) -> None:
        self._dir = reports_dir

    def write(self, report: MatchingReport) -> list[Path]:
        """Rapor dosyalarını yazar."""
        slug = province_slug(report.province)
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            return [
                self._csv(f"unmatched_{slug}.csv", _UNMATCHED_HEADER, _unmatched_rows(report)),
                self._csv(
                    f"fuzzy_review_{slug}.csv",
                    _REVIEW_HEADER,
                    _review_rows(report, _previous_answers(self._dir / f"fuzzy_review_{slug}.csv")),
                ),
                self._csv(f"unmatched_osm_{slug}.csv", _OSM_HEADER, _osm_rows(report)),
                self._csv(f"urban_{slug}.csv", _URBAN_HEADER, _urban_rows(report)),
                self._json(f"matching_{slug}.json", _summary(report)),
            ]
        except OSError as error:
            raise OutputWriteError(f"Rapor yazılamadı ({self._dir}): {error}") from error

    def _csv(self, name: str, header: Sequence[str], rows: Iterable[Sequence[object]]) -> Path:
        path = self._dir / name
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(header)
            writer.writerows(rows)
        return path

    def _json(self, name: str, content: dict[str, object]) -> Path:
        path = self._dir / name
        path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path


_UNMATCHED_HEADER: Final = ("tuik_kodu", "il", "ilce", "ad", "tur", "nufus")


_REVIEW_HEADER: Final = (
    "tuik_kodu",
    "ilce",
    "tuik_adi",
    "osm_adi",
    "osm_turu",
    "ad_mesafesi",
    "ilce_disinda",
    "esit_aday_sayisi",
    "enlem",
    "boylam",
    "osm_baglantisi",
    "takma_adla",
    "dogru_mu",
    "not",
)


_OSM_HEADER: Final = ("osm_id", "tur", "ad", "ilce", "enlem", "boylam", "osm_baglantisi")


_URBAN_HEADER: Final = ("tuik_kodu", "ilce", "ad", "nufus", "osm_turu", "osm_baglantisi")


def _unmatched_rows(report: MatchingReport) -> Iterable[Sequence[object]]:
    for match in report.matches:
        if match.place is None:
            r = match.registered
            yield (r.tuik_code, r.province, r.district, r.name, r.kind.value, r.population)


def _previous_answers(path: Path) -> dict[tuple[str, str], tuple[str, str]]:
    """Önceki kontrol dosyasındaki cevaplar: (TÜİK kodu, OSM bağlantısı) → (dogru_mu, not)."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.DictReader(handle, delimiter=";")
        return {
            (row.get("tuik_kodu") or "", row.get("osm_baglantisi") or ""): (
                row.get("dogru_mu") or "",
                row.get("not") or "",
            )
            for row in rows
            if row.get("dogru_mu") or row.get("not")
        }


def _review_rows(
    report: MatchingReport, answers: dict[tuple[str, str], tuple[str, str]]
) -> Iterable[Sequence[object]]:
    for match in report.review_sample:
        place = _place(match)
        verdict, note = answers.get((match.registered.tuik_code, _link(place)), ("", ""))
        yield (
            match.registered.tuik_code,
            match.registered.district,
            match.registered.name,
            place.label,
            place.place_type,
            match.name_distance,
            "E" if match.outside_district else "H",
            match.alternatives,
            f"{place.location.lat:.6f}",
            f"{place.location.lon:.6f}",
            _link(place),
            "E" if match.via_alias else "H",
            verdict,
            note,
        )


def _osm_rows(report: MatchingReport) -> Iterable[Sequence[object]]:
    for located in report.unused_places:
        place = located.place
        yield (
            place.osm_id,
            place.place_type,
            place.label,
            located.district,
            f"{place.location.lat:.6f}",
            f"{place.location.lon:.6f}",
            _link(place),
        )


def _urban_rows(report: MatchingReport) -> Iterable[Sequence[object]]:
    for match in report.urban:
        place = _place(match)
        r = match.registered
        yield (r.tuik_code, r.district, r.name, r.population, place.place_type, _link(place))


def _summary(report: MatchingReport) -> dict[str, object]:
    summary = report.summary
    return {
        "il": report.province,
        "tuik_kayit": summary.total,
        "birebir": summary.exact,
        "bulanik": summary.fuzzy,
        "eslesmeyen": summary.unmatched,
        "kirsal_kayit": summary.rural_total,
        "kirsal_eslesen": summary.rural_matched,
        "kirsal_eslesme_orani": round(summary.rural_match_rate, 4),
        "asgari_eslesme_orani": report.min_match_rate,
        "eslesme_esigi_saglandi": report.accepted,
        "bulanik_kontrol_ornegi": len(report.review_sample),
        "bulanik_azami_hata_orani": report.max_fuzzy_error_rate,
        "bulanik_hata_kontrolu": (
            "elle kontrol bekliyor (fuzzy_review CSV → dogru_mu)"
            if report.review_sample
            else "gerekmiyor (bulanık eşleşme yok)"
        ),
        "kentsel_sayilan_mahalle": len(report.urban),
        "nufusu_bilinmeyen_mezra": len(report.hamlets),
        "tuik_karsiligi_olmayan_osm_yeri": len(report.unused_places),
        "yazilan_yerlesim": report.settlements_written,
        "konum_duzeltmeleri": [
            {
                "tuik_kodu": a.override.tuik_code,
                "ad": a.match.registered.name,
                "ilce": a.match.registered.district,
                "kayma_m": a.shift_m,
                "gerekce": a.override.reason,
                "kaynak": a.override.source,
            }
            for a in report.location_overrides
        ],
        "girdiler": [
            {"kaynak": f.source, "dosya": f.file_path, "sha256": f.checksum} for f in report.inputs
        ],
    }


def _place(match: SettlementMatch) -> OsmPlace:
    if match.place is None:  # pragma: no cover - örneklem yalnızca eşleşenlerden seçilir.
        raise ValueError("Eşleşmeyen kayıt kontrol örneğine giremez.")
    return match.place


def _link(place: OsmPlace) -> str:
    kind = "node" if place.element is OsmElement.NODE else "way"
    return f"{_OSM_URL}/{kind}/{place.element_id}"
