"""``ArchiveStorage`` portunun yerel dosya sistemi uygulaması.

Düzen: ``{veri_klasörü}/raw/{kaynak}/{YYYY-AA-GG}/{dosya}``. Dosyalar değiştirilmez.
"""

import hashlib
import shutil
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Final

_RAW_FOLDER: Final = "raw"


_HASH_CHUNK_BYTES: Final = 1 << 20


# İndirici ve kaynakların yarım iş için kullandığı ekler (bkz. HttpxGateway, FirmsSource).
_PARTIAL_SUFFIXES: Final = (".part", ".part.validator", ".progress")


class LocalArchiveStorage:
    """Veri klasörü altındaki ham arşiv."""

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir.resolve()

    def destination(self, source_id: str, day: date, file_name: str) -> Path:
        """Hedef yol; klasörü oluşturur."""
        folder = self._data_dir / _RAW_FOLDER / source_id / day.isoformat()
        folder.mkdir(parents=True, exist_ok=True)
        return folder / file_name

    def exists(self, path: Path) -> bool:
        """Tamamlanmış dosya var mı? (``.part`` dosyaları sayılmaz)."""
        return path.is_file()

    def checksum(self, path: Path) -> str:
        """SHA-256 özeti; büyük dosyalar parça parça okunur."""
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(_HASH_CHUNK_BYTES), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def relative(self, path: Path) -> PurePosixPath:
        """Veri klasörüne göreli yol (POSIX biçiminde)."""
        return PurePosixPath(path.resolve().relative_to(self._data_dir).as_posix())

    def discard(self, path: Path) -> None:
        """Dosyayı siler; günün klasörü boş kaldıysa onu da kaldırır."""
        path.unlink(missing_ok=True)
        folder = path.parent
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()

    def remove(self, file_path: str) -> None:
        """Göreli yoldaki dosyayı siler (saklama kuralı); veri klasörü dışına çıkılamaz."""
        path = (self._data_dir / file_path).resolve()
        if not path.is_relative_to(self._data_dir / _RAW_FOLDER):
            raise ValueError(f"Arşiv dışında bir yol silinemez: {file_path}")
        self.discard(path)

    def remove_stale_partials(self, source_id: str, today: date) -> None:
        """Önceki günlerin klasörlerinde kalan yarım dosyaları ve boş klasörleri temizler.

        Bugünün yarım dosyalarına dokunulmaz: aynı gün yeniden çalıştırmada indirme oradan
        sürer.
        """
        source_folder = self._data_dir / _RAW_FOLDER / source_id
        if not source_folder.is_dir():
            return
        for day_folder in source_folder.iterdir():
            if not day_folder.is_dir() or day_folder.name == today.isoformat():
                continue
            for leftover in day_folder.iterdir():
                if leftover.name.endswith(_PARTIAL_SUFFIXES):
                    leftover.unlink()
            if not any(day_folder.iterdir()):
                day_folder.rmdir()

    def copy_into(self, source_file: Path, destination: Path) -> None:
        """Kopyalar; yarım kopya hedefte görünmesin diye önce ``.part`` adına yazar."""
        part = destination.with_name(destination.name + ".part")
        shutil.copy2(source_file, part)
        part.replace(destination)
