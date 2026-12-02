"""TAYERS komut satırı arayüzü.

Kullanım::

    tayers validate-config           # config.yaml dosyasını doğrular
    tayers check-schema              # veritabanı şemasının uyumunu doğrular
    tayers sources                   # veri kaynaklarını listeler
    tayers fetch osm geoboundaries   # kaynakları indirip arşive alır (ya da: fetch all)
    tayers import tuik dosya.xlsx    # elle indirilen dosyayı arşive alır

Çıkış kodları (her durum ayrı koddur; betikler bunlara güvenebilir):

* 0  – başarılı
* 2  – hatalı komut kullanımı (argparse)
* 10 – şema uyumsuz (analiz motoru veritabanına yazmamalı)
* 20 – beklenen bir hata (ayar dosyası, bağlantı, indirme vb.)
* 30 – otomatik sonuç kalite kapısında bekletildi (``run-job``)
* 70 – beklenmeyen hata (yazılım hatası; yığın izi yazdırılır)

Yeni bir komut eklemek için ``entrypoints/commands`` altına bir :class:`Command` eklenir;
ayrıştırıcı ve çalıştırıcı değişmez (Open/Closed).
"""

from __future__ import annotations

import argparse
import os
import sys
import traceback
from collections.abc import Callable, Mapping, Sequence
from typing import TextIO

from tayers_analysis import __version__
from tayers_analysis.cli.command import Command, CommandContext, ExitCode
from tayers_analysis.cli.commands import COMMANDS
from tayers_analysis.cli.composition import Container
from tayers_analysis.shared.domain.errors import TayersError
from tayers_analysis.shared.infrastructure.config.runtime_settings import RuntimeSettings

__all__ = ["COMMANDS", "ExitCode", "main"]


def _build_parser(commands: Sequence[Command]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tayers", description="TAYERS analiz motoru")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="KOMUT")
    for command in commands:
        command.configure(subparsers.add_parser(command.name, help=command.help))
    return parser


def main(
    argv: Sequence[str] | None = None,
    environ: Mapping[str, str] | None = None,
    out: TextIO | None = None,
    err: TextIO | None = None,
    container_factory: Callable[[RuntimeSettings], Container] = Container,
) -> int:
    """CLI giriş noktası.

    Parametreler testlerde gerçek ortam ve adaptörler yerine sahtelerini vermek
    içindir; normal kullanımda hepsi boş bırakılır.
    """
    out = out or sys.stdout
    err = err or sys.stderr
    arguments = _build_parser(COMMANDS).parse_args(argv)
    command = next(command for command in COMMANDS if command.name == arguments.command)

    settings = RuntimeSettings.from_environment(os.environ if environ is None else environ)
    with container_factory(settings) as container:
        context = CommandContext(services=container, out=out, args=arguments)
        try:
            return command.run(context)
        except TayersError as error:
            err.write(f"HATA: {error}\n")
            return ExitCode.ERROR
        except Exception:  # Son savunma hattı: yazılım hatası, gizlenmez.
            err.write("BEKLENMEYEN HATA (lütfen bildirin):\n")
            traceback.print_exc(file=err)
            return ExitCode.UNEXPECTED_ERROR


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
