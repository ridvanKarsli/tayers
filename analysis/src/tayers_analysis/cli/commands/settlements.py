"""Yerleşim komutları (Sürüm 1a, Adım 3): TÜİK–OSM eşleştirmesi."""

import argparse

from tayers_analysis.cli.command import Command, CommandContext, ExitCode
from tayers_analysis.cli.commands.setup import report_schema
from tayers_analysis.settlements.application.ports import MatchingReport


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "provinces",
        nargs="*",
        metavar="IL",
        help="Eşleştirilecek iller (verilmezse config.yaml → study_area.provinces).",
    )


def _match(context: CommandContext) -> ExitCode:
    if (schema := report_schema(context)) is not ExitCode.OK:
        return schema
    provinces: list[str] = context.args.provinces or context.services.study_provinces()

    def progress(message: str) -> None:
        context.out.write(f"  … {message}\n")

    use_case = context.services.match_settlements(progress=progress)
    all_accepted = True
    for province in provinces:
        context.out.write(f"\n» {province}\n")
        report = use_case.execute(province)
        _write_report(context, report)
        all_accepted &= report.accepted
    return ExitCode.OK if all_accepted else ExitCode.ERROR


def _write_report(context: CommandContext, report: MatchingReport) -> None:
    s = report.summary
    reports = context.services.settings.reports_dir
    out = context.out
    out.write(
        f"  TÜİK kaydı: {s.total} | birebir: {s.exact} | bulanık: {s.fuzzy} | "
        f"eşleşmeyen: {s.unmatched}\n"
        f"  Kırsal birimlerde eşleşme: {s.rural_matched}/{s.rural_total} "
        f"(%{s.rural_match_rate * 100:.1f}; eşik %{report.min_match_rate * 100:.0f})\n"
        f"  Nüfusu bilinmeyen mezra: {len(report.hamlets)} | "
        f"TÜİK karşılığı olmayan OSM yeri: {len(report.unused_places)}\n"
        f"  Veritabanına yazılan yerleşim: {report.settlements_written}\n"
    )
    if report.accepted:
        out.write(
            "  ✓ Eşleşme oranı kabul eşiğini sağlıyor. Kabulün ikinci yarısı elle kontrol: "
            f"bulanık örneklemde hata %{report.max_fuzzy_error_rate * 100:.0f}'in altında olmalı.\n"
        )
    else:
        out.write("  ✗ Eşleşme oranı kabul eşiğinin altında; eşleşmeyenleri inceleyin.\n")
    out.write(
        f"  Raporlar: {reports}/ (eşleşmeyenler, bulanık kontrol örneği "
        f"{len(report.review_sample)} kayıt: dogru_mu sütununu E/H ile doldurun)\n"
    )


SETTLEMENT_COMMANDS: tuple[Command, ...] = (
    Command(
        "match-settlements",
        "TÜİK köy/mahallelerini OSM yerleriyle eşleştirir ve yerleşimleri kaydeder.",
        _match,
        _configure,
    ),
)
