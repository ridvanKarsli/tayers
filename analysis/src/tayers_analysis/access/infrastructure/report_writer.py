"""Çekirdek motor raporları.

``access_{il}.csv`` (yerleşim başına), ``access_{il}.json`` ve bağımsız denetim
``access_check_{il}.csv`` (D-075, D-077).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Final

from tayers_analysis.access.application.ports import AccessReport, CriticalRoad
from tayers_analysis.shared.application.errors import OutputWriteError
from tayers_analysis.shared.infrastructure.report_files import province_slug

_HEADER: Final = (
    "yerlesim_id",
    "ad",
    "ilce",
    "kirsal",
    "nufus",
    "hane",
    "guvenli_bolge",
    "kenar_ayrik_cikis",
    "dugum_ayrik_cikis",
    "tek_kapatmada_kalan",
    "kritik_kavsak_sayisi",
    "kritik_yol_sayisi",
    "darbogaz_arac_saat",
    "cikis_basina_hane",
    "serit_basina_nufus",
    "cova_gereken_cikis",
    "cova_eksik",
    "ucsb_cikis",
)


_CHECK_HEADER: Final = (
    "yerlesim_id",
    "ad",
    "ilce",
    "nufus",
    "dugum_ayrik_cikis",
    "osm_sinir_kesisimi",
    "osm_ana_yol",
    "osm_tali_yol",
    "merkezde_yol",
    "merkezde_yapi",
    "bayraklar",
    "kritik_yol",
)


def _yes_no(value: bool | None) -> str:
    return "" if value is None else ("E" if value else "H")


def _number(value: float | None) -> str:
    return "" if value is None else f"{value:.1f}"


class CsvAccessReportWriter:
    """``AccessReportWriter`` portu."""

    def __init__(self, reports_dir: Path) -> None:
        self._dir = reports_dir

    def write(self, report: AccessReport) -> list[Path]:
        """CSV ve JSON özetini yazar."""
        slug = province_slug(report.summary.province)
        records = {r.settlement_id: r for r in report.records}
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            table = self._dir / f"access_{slug}.csv"
            with table.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle, delimiter=";")
                writer.writerow(_HEADER)
                for site in report.sites:
                    r = records[site.settlement_id]
                    writer.writerow(
                        (
                            site.settlement_id,
                            site.name,
                            site.district,
                            _yes_no(site.is_rural),
                            site.population if site.population is not None else "",
                            site.households if site.households is not None else "",
                            r.safe_zone_status.value,
                            _optional(r.edge_disjoint_exits),
                            _optional(r.node_disjoint_exits),
                            _optional(r.worst_single_closure_exits),
                            len(r.critical_node_ids),
                            len(r.critical_edge_ids),
                            _optional(r.bottleneck_capacity_vph),
                            _number(r.households_per_exit),
                            _number(r.pop_per_lane),
                            _optional(r.cova_required_exits),
                            _yes_no(r.cova_deficit),
                            _optional(r.ucsb_style_exits),
                        )
                    )
            summary = self._dir / f"access_{slug}.json"
            s = report.summary
            content = {
                "il": s.province,
                "yerlesim": s.settlements,
                "degerlendirilen": s.evaluated,
                "guvenli_bolge_kademeleri": dict(s.by_tier),
                "tek_cikisli": s.single_exit,
                "cikissiz": s.no_exit,
                "cova_eksik": s.cova_deficit,
                "denetim_tutarsiz": s.audit_inconsistent,
                "denetim_elle_bakilmali": s.audit_to_review,
                "veri_surumu": s.data_version,
            }
            summary.write_text(
                json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            check = self._dir / f"access_check_{slug}.csv"
            with check.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle, delimiter=";")
                writer.writerow(_CHECK_HEADER)
                for site in report.sites:
                    audit = report.audits.get(site.settlement_id)
                    if audit is None:
                        continue
                    writer.writerow(
                        (
                            site.settlement_id,
                            site.name,
                            site.district,
                            site.population if site.population is not None else "",
                            _optional(records[site.settlement_id].node_disjoint_exits),
                            audit.crossings.boundary_crossings,
                            audit.crossings.major_ways,
                            audit.crossings.minor_ways,
                            audit.crossings.roads_near_center,
                            audit.crossings.built_near_center,
                            " ".join(flag.value for flag in audit.flags),
                            " ".join(_critical(road) for road in audit.critical_roads[:3]),
                        )
                    )
        except OSError as error:
            raise OutputWriteError(f"Rapor yazılamadı ({self._dir}): {error}") from error
        return [table, summary, check]


def _critical(road: CriticalRoad) -> str:
    """``way/123@37.12345,28.12345(1.2km)``: OSM'de açılıp uyduyla karşılaştırılabilir."""
    at = road.location
    return f"way/{road.osm_way_id}@{at.lat:.5f},{at.lon:.5f}({road.distance_m / 1000:.1f}km)"


def _optional(value: int | None) -> str | int:
    return "" if value is None else value
