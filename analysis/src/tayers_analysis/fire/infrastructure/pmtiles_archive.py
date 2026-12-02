"""``TileArchive`` portunun PMTiles uygulaması (D-104).

Her katman tek bir ``{ad}.pmtiles`` dosyasıdır (``data/processed/tiles/``). Ön yüz dosyayı
salt okunur bağlar ve karoları kendi adresinden verir. Yeni küme önce geçici adla yazılır, hatasız
biterse eskisinin yerine geçer: ön yüz hiçbir zaman yarım dosya görmez. Veri sürümü dosyanın
üst verisindedir (``version``); ön yüz karo adresine ekler, böylece tarayıcı önbelleği tazelenir.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pmtiles.reader import MmapSource, Reader
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer

from tayers_analysis.fire.application.ports import TileSink
from tayers_analysis.shared.application.errors import OutputWriteError

_SUFFIX: Final = ".pmtiles"
_E7: Final = 10_000_000


class _WriterSink:
    def __init__(self, writer: Writer) -> None:
        self._writer = writer
        self.count = 0

    def put(self, z: int, x: int, y: int, png: bytes) -> None:
        self._writer.write_tile(zxy_to_tileid(z, x, y), png)
        self.count += 1


class PmTilesArchive:
    """Karo kümelerini PMTiles dosyaları olarak saklar."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def path(self, name: str) -> Path:
        """Kümenin dosyası."""
        return self._directory / f"{name}{_SUFFIX}"

    def version(self, name: str) -> str | None:
        """Kayıtlı kümenin veri sürümü (dosya yoksa ya da okunamıyorsa ``None``)."""
        path = self.path(name)
        if not path.is_file():
            return None
        try:
            with path.open("rb") as file:
                version = Reader(MmapSource(file)).metadata().get("version")
        except (OSError, ValueError):
            return None
        return version if isinstance(version, str) else None

    @contextmanager
    def writing(
        self, name: str, version: str, area: tuple[float, float, float, float]
    ) -> Iterator[TileSink]:
        """Yeni kümeyi yazar; blok hatasız biterse eskisinin yerine geçer."""
        target = self.path(name)
        partial = target.with_name(target.name + ".part")
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            with partial.open("wb") as file:
                writer = Writer(file)
                sink = _WriterSink(writer)
                yield sink
                if sink.count == 0:
                    raise OutputWriteError(f"{name}: hiç karo üretilmedi; küme yazılmadı.")
                west, south, east, north = area
                writer.finalize(
                    {
                        "tile_type": TileType.PNG,
                        "tile_compression": Compression.NONE,
                        "min_lon_e7": round(west * _E7),
                        "min_lat_e7": round(south * _E7),
                        "max_lon_e7": round(east * _E7),
                        "max_lat_e7": round(north * _E7),
                    },
                    {"name": name, "version": version},
                )
            partial.replace(target)
        except OSError as error:
            raise OutputWriteError(f"Karo kümesi yazılamadı ({name}): {error}") from error
        finally:
            partial.unlink(missing_ok=True)
