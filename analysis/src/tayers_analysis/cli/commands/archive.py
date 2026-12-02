"""Veri arşivi komutları (Sürüm 1a, Adım 2): kaynakları listele, indir, elle içe aktar."""

import argparse
from pathlib import Path

from tayers_analysis.archive.application.import_manual_file import (
    MANUAL_SOURCES,
    find_manual_source,
)
from tayers_analysis.archive.domain.archive import ArchiveReport
from tayers_analysis.cli.command import Command, CommandContext, ExitCode
from tayers_analysis.cli.commands.setup import report_schema
from tayers_analysis.shared.application.errors import UnknownDataSourceError
from tayers_analysis.shared.domain.errors import TayersError

ALL_SOURCES = "all"


def _list_sources(context: CommandContext) -> ExitCode:
    out = context.out
    out.write("Programla indirilen kaynaklar (tayers fetch <kaynak>):\n")
    for source_id, source in context.services.data_sources().items():
        out.write(f"  {source_id:<16} {source.description} [{source.license}]\n")
    out.write("\nElle indirilip içe aktarılan kaynaklar (tayers import <kaynak> <dosya>):\n")
    for manual in MANUAL_SOURCES:
        out.write(f"  {manual.source_id:<16} {manual.description} [{manual.license}]\n")
        out.write(f"  {'':<16} Nasıl: {manual.instructions}\n")
    return ExitCode.OK


def _configure_fetch(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "sources",
        nargs="+",
        metavar="KAYNAK",
        help=f"İndirilecek kaynak kimlikleri ya da hepsi için '{ALL_SOURCES}'.",
    )


def _fetch(context: CommandContext) -> ExitCode:
    if (schema := report_schema(context)) is not ExitCode.OK:
        return schema
    available = context.services.data_sources()
    requested: list[str] = context.args.sources
    selected = list(available) if ALL_SOURCES in requested else requested
    unknown = [source_id for source_id in selected if source_id not in available]
    if unknown:
        raise UnknownDataSourceError(
            f"Bilinmeyen kaynak: {', '.join(unknown)}. Bilinenler: {', '.join(available)}"
        )

    # Bir kaynağın hatası diğerlerini durdurmaz; sonunda hepsi özetlenir.
    use_case = context.services.archive_data_source()
    failed: list[str] = []
    for source_id in selected:
        context.out.write(f"\n» {source_id}: {available[source_id].description}\n")
        try:
            report = use_case.execute(available[source_id])
        except TayersError as error:  # Plan aşaması hataları (katalog, anahtar vb.)
            context.out.write(f"  ! alınamadı: {error}\n")
            failed.append(source_id)
            continue
        _write_report(context, report)
        if not report.succeeded:
            failed.append(source_id)

    if failed:
        context.out.write(
            f"\nTamamlanamayan kaynaklar: {', '.join(failed)}. Aynı komutu yeniden çalıştırın; "
            "tamamlanan dosyalar yeniden indirilmez.\n"
        )
        return ExitCode.ERROR
    return ExitCode.OK


def _configure_import(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("source", metavar="KAYNAK", choices=[m.source_id for m in MANUAL_SOURCES])
    parser.add_argument("file", metavar="DOSYA", type=Path, help="Elle indirilen dosyanın yolu.")


def _import(context: CommandContext) -> ExitCode:
    if (schema := report_schema(context)) is not ExitCode.OK:
        return schema
    manual = find_manual_source(context.args.source)
    report = context.services.import_manual_file().execute(manual, context.args.file)
    _write_report(context, report)
    return ExitCode.OK


def _write_report(context: CommandContext, report: ArchiveReport) -> None:
    out = context.out
    for entry in report.archived:
        out.write(f"  + arşive alındı: {entry.file_path} (sha256 {entry.checksum[:12]}…)\n")
    for path in report.duplicates:
        out.write(f"  = zaten arşivde: {path}\n")
    for name in report.missing:
        out.write(f"  - sunucuda yok (isteğe bağlı, atlandı): {name}\n")
    for failure in report.failures:
        out.write(f"  ! alınamadı: {failure}\n")
    if report.is_empty and not report.missing and not report.failures:
        out.write("  (arşive yeni dosya girmedi)\n")


ARCHIVE_COMMANDS: tuple[Command, ...] = (
    Command("sources", "Veri kaynaklarını ve nasıl alındıklarını listeler.", _list_sources),
    Command(
        "fetch",
        "Kaynakları indirip yerel arşive alır ve data_versions tablosuna kaydeder.",
        _fetch,
        _configure_fetch,
    ),
    Command(
        "import",
        "Elle indirilen bir dosyayı (TÜİK, EFFIS) arşive alır ve kaydeder.",
        _import,
        _configure_import,
    ),
)
