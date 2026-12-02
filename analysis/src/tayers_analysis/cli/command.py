"""CLI komutlarının ortak türleri.

Çıkış kodları, komutların ihtiyaç duyduğu servisler, bağlam ve komut tanımı.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum
from typing import TYPE_CHECKING, Protocol, TextIO

if TYPE_CHECKING:
    from tayers_analysis.access.application.compute_access import ComputeAccess
    from tayers_analysis.archive.application.archive_data_source import ArchiveDataSource
    from tayers_analysis.archive.application.import_manual_file import ImportManualFile
    from tayers_analysis.archive.application.ports import DataSource
    from tayers_analysis.automation.application.scheduler import Scheduler
    from tayers_analysis.fire.application.compute_fire_exposure import ComputeFireExposure
    from tayers_analysis.fire.application.import_fire_history import ImportFireHistory
    from tayers_analysis.fire.application.map_tiles import RenderMapTiles
    from tayers_analysis.settlements.application.match_settlements import MatchSettlements
    from tayers_analysis.shared.application.config import AnalysisConfig
    from tayers_analysis.shared.application.verify_schema import VerifySchemaCompatibility
    from tayers_analysis.shared.infrastructure.config.runtime_settings import RuntimeSettings
    from tayers_analysis.sources.application.load_sources import LoadSources


class ExitCode(IntEnum):
    """Komutların çıkış kodları (her durum ayrı koddur; betikler bunlara güvenebilir)."""

    OK = 0
    SCHEMA_INCOMPATIBLE = 10
    ERROR = 20
    HELD = 30  # Otomatik sonuç kalite kapısını geçemedi; yayımlanmış sonuç yerinde.
    UNEXPECTED_ERROR = 70  # sysexits.h EX_SOFTWARE


class Services(Protocol):
    """Komutların kullandığı servisler. Komutlar somut ``Container``'ı bilmez (DIP)."""

    @property
    def settings(self) -> RuntimeSettings:
        """Çalışma ortamı ayarları."""
        ...

    def config(self) -> AnalysisConfig:
        """Doğrulanmış analiz ayarları."""
        ...

    def verify_schema(self) -> VerifySchemaCompatibility:
        """Şema uyumluluk kontrolü."""
        ...

    def data_sources(self, progress: Callable[[str], None] | None = None) -> dict[str, DataSource]:
        """Programla indirilen kaynaklar."""
        ...

    def study_provinces(self) -> list[str]:
        """Çalışma alanının illeri (``"*"``: bütün iller)."""
        ...

    def archive_data_source(self) -> ArchiveDataSource:
        """Kaynak arşivleme kullanım senaryosu."""
        ...

    def import_manual_file(self) -> ImportManualFile:
        """Elle içe aktarma kullanım senaryosu."""
        ...

    def load_sources(self, progress: Callable[[str], None]) -> LoadSources:
        """Kaynak tablolarını arşivle eşitleme (D-080)."""
        ...

    def match_settlements(self, progress: Callable[[str], None]) -> MatchSettlements:
        """TÜİK-OSM yerleşim eşleştirmesi."""
        ...

    def compute_access(self, progress: Callable[[str], None]) -> ComputeAccess:
        """Çekirdek motor."""
        ...

    def import_fires(self, progress: Callable[[str], None]) -> ImportFireHistory:
        """FIRMS geçmiş yangınlarını yükleme."""
        ...

    def compute_fire(self, progress: Callable[[str], None]) -> ComputeFireExposure:
        """Yangın modülü (statik)."""
        ...

    def render_tiles(self, progress: Callable[[str], None]) -> RenderMapTiles:
        """Haritanın Türkiye geneli karoları (orman, arazi kabartması)."""
        ...

    def scheduler(self, progress: Callable[[str], None]) -> Scheduler:
        """Zamanlayıcı ve tanımlı işleri (otomatik güncelleme)."""
        ...


@dataclass(frozen=True, slots=True)
class CommandContext:
    """Bir komutun çalışmak için ihtiyaç duyduğu her şey."""

    services: Services
    out: TextIO
    args: argparse.Namespace


def _no_arguments(_: argparse.ArgumentParser) -> None:
    """Argüman almayan komutlar için."""


@dataclass(frozen=True, slots=True)
class Command:
    """Bir CLI komutu: adı, açıklaması, argümanları ve çalıştırılacak fonksiyon."""

    name: str
    help: str
    run: Callable[[CommandContext], ExitCode]
    configure: Callable[[argparse.ArgumentParser], None] = _no_arguments
