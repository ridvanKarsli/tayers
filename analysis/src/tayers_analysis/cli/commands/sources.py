"""Kaynak tabloları komutu (D-080): arşivdeki sınır ve TÜİK dosyalarını veritabanına yükler.

Eşleştirme ve hesap komutları bunu kendiliğinden yapar; komut, yüklemeyi elle görmek ya da
``--force`` ile zorlamak içindir.
"""

import argparse

from tayers_analysis.cli.command import Command, CommandContext, ExitCode
from tayers_analysis.cli.commands.setup import report_schema
from tayers_analysis.sources.application.load_sources import unmatched_message
from tayers_analysis.sources.application.ports import LoadOutcome, SourceTable

_LABELS = {
    SourceTable.BOUNDARIES: "İl ve ilçe sınırları",
    SourceTable.TUIK: "TÜİK kayıtları",
    SourceTable.HOUSEHOLDS: "Hanehalkı büyüklükleri",
}


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--force", action="store_true", help="Güncel olsa da yeniden yükle.")


def _load(context: CommandContext) -> ExitCode:
    if (schema := report_schema(context)) is not ExitCode.OK:
        return schema

    def progress(message: str) -> None:
        context.out.write(f"  … {message}\n")

    report = context.services.load_sources(progress=progress).execute(force=context.args.force)
    for load in report.loads:
        label = _LABELS[load.source]
        if load.outcome is LoadOutcome.LOADED:
            context.out.write(f"  {label}: {load.rows} satır yüklendi ({load.files} dosya)\n")
        else:
            context.out.write(f"  {label}: güncel ({load.files} dosya)\n")
    if report.unmatched_districts:
        context.out.write(f"  {unmatched_message(report.unmatched_districts)}\n")
        return ExitCode.ERROR
    context.out.write("  TÜİK ilçelerinin hepsi sınır tablosunda var.\n")
    return ExitCode.OK


SOURCE_COMMANDS: tuple[Command, ...] = (
    Command(
        "load-sources",
        "Arşivdeki il/ilçe sınırlarını ve TÜİK kayıtlarını veritabanına yükler.",
        _load,
        _configure,
    ),
)
