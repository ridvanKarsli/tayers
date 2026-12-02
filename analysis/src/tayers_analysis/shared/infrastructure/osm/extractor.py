"""OSM dosyasından bölge kesme (``OsmExtractor`` portu, ``osmium extract``).

Türkiye dosyası (~650 MB) her çalıştırmada baştan okunmaz: il, yol ağı yarıçapı payıyla bir kez
kesilir ve ``data/processed/osm/`` altında saklanır. Kesit adı kaynak dosyanın özetini ve
dikdörtgeni içerir; OSM yeniden indirilirse ya da alan değişirse yeni kesit üretilir.

``osmium extract`` C++ ile yazılmıştır. En az belleği isteyen ``simple`` stratejisi kullanılır:
alandaki düğümler ve onlara dokunan yollar alınır; alan dışına taşan yolun dışarıdaki düğümleri
alınmaz. Kesit ilin 30 km dışına kadar uzandığından bu, ilin içindeki sonuçları etkilemez
(DECISIONS D-040).
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Collection, Sequence
from pathlib import Path
from typing import Final

from tayers_analysis.shared.application.errors import (
    ConfigurationError,
    InputDataError,
    OutputWriteError,
)
from tayers_analysis.shared.domain.geo import BoundingBox

Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


_STDERR_TAIL: Final = 500


_SUFFIXES: Final = (".osm.pbf", ".osm.pbf.part")


# Çekirdeğin bellek yetmeyince süreci öldürmesi (SIGKILL): Python -9, kabuk 137 bildirir.
_OUT_OF_MEMORY_CODES: Final = frozenset({-9, 137})


def _run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603


class OsmiumToolExtractor:
    """``OsmExtractor`` portunun ``osmium-tool`` uygulaması."""

    def __init__(self, cache_dir: Path, run: Runner = _run, executable: str = "osmium") -> None:
        self._cache_dir = cache_dir
        self._run = run
        self._executable = executable

    def prune(self, keep_checksums: Collection[str]) -> int:
        """Artık arşivde olmayan OSM dosyalarından üretilmiş kesitleri siler; silinen sayısı."""
        if not self._cache_dir.is_dir():
            return 0
        keep = {checksum[:12] for checksum in keep_checksums}
        removed = 0
        for cached in self._cache_dir.iterdir():
            prefix = cached.name.split("_", 1)[0]
            if cached.is_file() and cached.name.endswith(_SUFFIXES) and prefix not in keep:
                cached.unlink()
                removed += 1
        return removed

    def extract(self, source: Path, source_checksum: str, area: BoundingBox) -> Path:
        """Kesitin yolu; daha önce üretildiyse yeniden üretilmez."""
        target = self._cache_dir / f"{source_checksum[:12]}_{_area_key(area)}.osm.pbf"
        if target.exists():
            return target
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise ConfigurationError(f"Kesit klasörü oluşturulamadı: {error}") from error
        partial = target.with_name(target.name + ".part")
        command = [
            self._executable,
            "extract",
            "--bbox",
            area.as_csv(),
            "--strategy",
            "simple",
            "--output-format",
            "pbf",
            "--overwrite",
            "--output",
            str(partial),
            str(source),
        ]
        try:
            completed = self._run(command)
        except FileNotFoundError as error:
            raise ConfigurationError(
                "osmium-tool bulunamadı. Docker imajını yeniden derleyin: "
                "docker compose build analysis"
            ) from error
        except OSError as error:
            raise ConfigurationError(f"osmium-tool çalıştırılamadı: {error}") from error
        if completed.returncode != 0:
            partial.unlink(missing_ok=True)
            raise InputDataError(_failure_message(completed))
        try:
            partial.replace(target)
        except OSError as error:
            raise OutputWriteError(f"OSM kesiti kaydedilemedi: {error}") from error
        return target


def _failure_message(completed: subprocess.CompletedProcess[str]) -> str:
    """Osmium'un hata çıktısı; çıktı yoksa çıkış kodundan neden tahmin edilir."""
    detail = completed.stderr.strip()[-_STDERR_TAIL:]
    if completed.returncode in _OUT_OF_MEMORY_CODES:
        return (
            f"OSM kesiti üretilirken bellek yetmedi (osmium çıkış kodu {completed.returncode}). "
            "Docker'ın belleğini artırın; Colima için: colima stop && colima start --memory 4"
        )
    return f"OSM kesiti üretilemedi (osmium çıkış kodu {completed.returncode}): {detail or '-'}"


def _area_key(area: BoundingBox) -> str:
    values = (area.min_lon, area.min_lat, area.max_lon, area.max_lat)
    return "_".join(f"{value:.4f}" for value in values).replace("-", "m").replace(".", "p")
