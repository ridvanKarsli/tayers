"""Yangın modülü raporları: ``fire_{il}.csv`` (yerleşim başına) ve ``fire_{il}.json`` (özet)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Final

from tayers_analysis.fire.application.ports import ExposureRecord, FireReport
from tayers_analysis.fire.domain.risk import RiskScore
from tayers_analysis.shared.application.errors import OutputWriteError
from tayers_analysis.shared.infrastructure.report_files import province_slug

_HEADER: Final = (
    "yerlesim_id",
    "ad",
    "ilce",
    "nufus",
    "durum",
    "orman_orani_1km",
    "sinira_yakin_orman",
    "ormanla_temasli",
    "cikis_sayisi",
    "ormanli_cikis",
    "ormansiz_cikis",
    "en_iyi_cikis_orman_orani",
    "nufus_kapasite",
    "firms_10y",
    "firms_10y_km2",
    "yanmis_alan_ha",
    "risk_puani",
    "risk_sinifi",
)


class CsvFireReportWriter:
    """``FireReportWriter`` portu."""

    def __init__(self, reports_dir: Path) -> None:
        self._dir = reports_dir

    def write(self, report: FireReport) -> list[Path]:
        """CSV ve JSON özetini yazar."""
        slug = province_slug(report.summary.province)
        records = {r.settlement_id: r for r in report.records}
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            table = self._dir / f"fire_{slug}.csv"
            with table.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle, delimiter=";")
                writer.writerow(_HEADER)
                for site in report.sites:
                    r = records[site.settlement_id]
                    score = report.scores.get(site.settlement_id)
                    writer.writerow(
                        (
                            site.settlement_id,
                            site.name,
                            site.district,
                            _optional(site.population),
                            _status(r, score),
                            _ratio(r.forest_ratio_1km),
                            _yes_no(r.forest_near_edge),
                            _yes_no(r.forest_contact),
                            _optional(site.node_disjoint_exits),
                            _optional(r.forest_exits),
                            _optional(r.non_forest_exits),
                            _ratio(r.exit_forest_ratio),
                            _number(r.pop_per_capacity, 3),
                            r.fires_10y_count,
                            _number(r.fires_10y_density, 3),
                            _number(r.burned_ha_10y, 1),
                            _number(score.score if score else None, 1),
                            score.risk_class if score else "",
                        )
                    )
            summary = self._dir / f"fire_{slug}.json"
            s = report.summary
            content = {
                "il": s.province,
                "yerlesim": s.settlements,
                "ormanla_temasli": s.forest_contact,
                "puanlanan": s.scored,
                "temasli_degerlendirilemeyen": s.unscored_contact,
                "risk_siniflari": dict(sorted(s.by_class.items())),
                "tek_cikisli": s.single_exit,
                "yeniden_puanlanan": s.rescored_population,
                "gecmis_yangin_penceresi": [
                    s.history_window.start.isoformat(),
                    s.history_window.end.isoformat(),
                ],
                "firms_veri_sonu": s.history_data_end.isoformat(),
                "firms_urunleri": list(s.firms_products),
                "effis_yanmis_alan": s.burned_area_available,
                "veri_surumu": s.data_version,
            }
            summary.write_text(
                json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        except OSError as error:
            raise OutputWriteError(f"Rapor yazılamadı ({self._dir}): {error}") from error
        return [table, summary]


def _status(record: ExposureRecord, score: RiskScore | None) -> str:
    if score is not None:
        return "puanlandı"
    if not record.forest_contact:
        return "ormanla temaslı değil"
    return "değerlendirilemedi"


def _yes_no(value: bool | None) -> str:
    return "" if value is None else ("E" if value else "H")


def _ratio(value: float | None) -> str:
    return "" if value is None else f"{value:.3f}"


def _number(value: float | None, digits: int) -> str:
    return "" if value is None else f"{value:.{digits}f}"


def _optional(value: int | None) -> str | int:
    return "" if value is None else value
