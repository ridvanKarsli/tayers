"""Yangın modülü komutları (Sürüm 1a, Adım 5): geçmiş yangınları yükleme ve risk puanı."""

import argparse
from datetime import timedelta

from tayers_analysis.cli.command import Command, CommandContext, ExitCode
from tayers_analysis.cli.commands.setup import report_schema
from tayers_analysis.fire.application.ports import FireReport

_CLASS_ORDER = ("Düşük", "Orta", "Yüksek", "Çok yüksek")


def _configure_import(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--force", action="store_true", help="Güncel olsa da yeniden yükle.")


def _configure_compute(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "provinces",
        nargs="*",
        metavar="IL",
        help="Hesaplanacak iller (verilmezse config.yaml → study_area.provinces).",
    )


def _progress(context: CommandContext) -> "_Progress":
    return _Progress(context)


class _Progress:
    def __init__(self, context: CommandContext) -> None:
        self._out = context.out

    def __call__(self, message: str) -> None:
        self._out.write(f"  … {message}\n")


def _import(context: CommandContext) -> ExitCode:
    if (schema := report_schema(context)) is not ExitCode.OK:
        return schema
    context.out.write("\n» FIRMS geçmiş yangınları yükleniyor (yalnızca bitki örtüsü)\n")
    use_case = context.services.import_fires(progress=_progress(context))
    summary = use_case.execute(force=context.args.force)
    if not summary.loaded:
        context.out.write("  Yangın tablosu arşivle aynı; yüklenecek bir şey yok (--force).\n")
        return ExitCode.OK
    for product, count in summary.detections.items():
        first, last = summary.periods[product]
        context.out.write(f"  ✓ {product}: {count} tespit ({first} – {last})\n")
    for product, end in summary.standard_end.items():
        context.out.write(f"  {product} {end.isoformat()} gününe kadar; sonrası hızlı üründen.\n")
    for product, excluded in summary.excluded_static.items():
        if excluded:
            context.out.write(
                f"  {product}: sabit kaynak (sanayi) yakınındaki {excluded} tespit sayılmadı.\n"
            )
    return ExitCode.OK


def _compute(context: CommandContext) -> ExitCode:
    if (schema := report_schema(context)) is not ExitCode.OK:
        return schema
    provinces: list[str] = context.args.provinces or context.services.study_provinces()
    use_case = context.services.compute_fire(progress=_progress(context))
    for province in provinces:
        context.out.write(f"\n» {province}\n")
        _write_report(context, use_case.execute(province))
    return ExitCode.OK


def _configure_tiles(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--force", action="store_true", help="Güncel olsa da yeniden üret.")


def _render_tiles(context: CommandContext) -> ExitCode:
    if (schema := report_schema(context)) is not ExitCode.OK:
        return schema
    context.out.write("\n» Harita karoları (orman ve arazi kabartması, Türkiye geneli)\n")
    use_case = context.services.render_tiles(progress=_progress(context))
    report = use_case.execute(force=context.args.force)
    if not report.tiles:
        context.out.write("  Karolar güncel; üretilecek bir şey yok (--force).\n")
    for name, count in report.tiles.items():
        context.out.write(f"  ✓ {name}: {count} karo\n")
    return ExitCode.OK


def _write_report(context: CommandContext, report: FireReport) -> None:
    s = report.summary
    classes = " | ".join(f"{name}: {s.by_class.get(name, 0)}" for name in _CLASS_ORDER)
    window = s.history_window
    data_end = s.history_data_end
    coverage = (
        f"; son FIRMS tespiti {(data_end - timedelta(days=1)).isoformat()}"
        if data_end < window.end
        else ""
    )
    effis = "" if s.burned_area_available else " | EFFIS yanmış alan verisi yok (yalnızca FIRMS)"
    context.out.write(
        f"  Yerleşim: {s.settlements} | ormanla temaslı: {s.forest_contact} | puanlanan: {s.scored}"
        f" | temaslı ama değerlendirilemeyen: {s.unscored_contact}\n"
        f"  Risk sınıfları → {classes}\n"
        f"  Puanlanan tek çıkışlı yerleşim: {s.single_exit} (en az Yüksek)\n"
        f"  Geçmiş yangın: {window.start.isoformat()} – {window.end.isoformat()}"
        f" ({', '.join(s.firms_products)}{coverage}){effis}\n"
        f"  Yeniden puanlanan: {s.rescored_population} yerleşim (aynı ayar sürümü, tüm iller)\n"
        f"  Raporlar: {context.services.settings.reports_dir}/fire_*.csv, fire_*.json "
        f"(veri sürümü {s.data_version})\n"
    )


FIRE_COMMANDS: tuple[Command, ...] = (
    Command(
        "import-fires",
        "Arşivdeki FIRMS dosyalarını geçmiş yangın tablosuna yükler.",
        _import,
        _configure_import,
    ),
    Command(
        "compute-fire",
        "Ormanla temas, çıkışların ormandan geçmesi, geçmiş yangın ve tahliye riskini hesaplar.",
        _compute,
        _configure_compute,
    ),
    Command(
        "render-tiles",
        "Haritanın Türkiye geneli karolarını (orman ve maki, arazi kabartması) üretir.",
        _render_tiles,
        _configure_tiles,
    ),
)
