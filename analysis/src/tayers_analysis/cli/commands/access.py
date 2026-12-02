"""Çekirdek motor komutu (Sürüm 1a, Adım 4): yerleşimlerin bağımsız çıkış sayıları."""

import argparse

from tayers_analysis.access.application.ports import AccessReport
from tayers_analysis.cli.command import Command, CommandContext, ExitCode
from tayers_analysis.cli.commands.setup import report_schema

_TIER_NAMES = {
    "strict": "sıkı",
    "relaxed": "gevşetilmiş orman eşiği",
    "district": "ilçe merkezi",
    "none": "değerlendirilemedi",
}


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "provinces",
        nargs="*",
        metavar="IL",
        help="Hesaplanacak iller (verilmezse config.yaml → study_area.provinces).",
    )


def _compute(context: CommandContext) -> ExitCode:
    if (schema := report_schema(context)) is not ExitCode.OK:
        return schema
    provinces: list[str] = context.args.provinces or context.services.study_provinces()

    def progress(message: str) -> None:
        context.out.write(f"  … {message}\n")

    use_case = context.services.compute_access(progress=progress)
    for province in provinces:
        context.out.write(f"\n» {province}\n")
        _write_report(context, use_case.execute(province))
    return ExitCode.OK


def _write_report(context: CommandContext, report: AccessReport) -> None:
    s = report.summary
    tiers = ", ".join(
        f"{_TIER_NAMES.get(tier, tier)}: {count}" for tier, count in sorted(s.by_tier.items())
    )
    context.out.write(
        f"  Yerleşim: {s.settlements} | değerlendirilen: {s.evaluated}\n"
        f"  Güvenli bölge kademesi → {tiers}\n"
        f"  Tek çıkışlı (düğüm-ayrık 1): {s.single_exit} | güvenli bölgeye ulaşamayan: {s.no_exit}"
        f" | Cova tablosunu karşılamayan: {s.cova_deficit}\n"
        f"  Bağımsız denetim (ham OSM) → tutarsız: {s.audit_inconsistent}"
        f" | elle bakılmalı: {s.audit_to_review} (access_check_*.csv)\n"
        f"  Raporlar: {context.services.settings.reports_dir}/access_*.csv, access_*.json "
        f"(veri sürümü {s.data_version})\n"
    )


ACCESS_COMMANDS: tuple[Command, ...] = (
    Command(
        "compute-access",
        "Yol ağını kurar; her yerleşimin güvenli bölgeye bağımsız çıkışlarını hesaplar.",
        _compute,
        _configure,
    ),
)
