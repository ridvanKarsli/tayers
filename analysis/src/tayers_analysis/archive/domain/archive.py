"""Yerel veri arşivinin domain kavramları (Şartname Bölüm 5 ve 11).

Çalışma anında hiçbir harici servise bağlanılmaz: her kaynak önceden indirilir ve
``data/raw/{kaynak}/{tarih}/`` altında değiştirilmeden, tarihli olarak saklanır.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import PurePosixPath


@dataclass(frozen=True, slots=True)
class PlannedFile:
    """Bir kaynaktan arşive alınacak tek dosya.

    Alanlar:
        file_name: Arşivdeki dosya adı (klasör içeremez).
        locator: Kaynağın dosyayı nasıl elde edeceğini gösteren, yalnızca o kaynağın
            yorumladığı değer: indirilen dosyalarda URL, FIRMS'te ``ÜRÜN/YIL``.
        optional: Sunucuda yoksa hata değil, raporda "eksik" olarak geçer (ör. deniz karosu).
        immutable: İçeriği yayımlandıktan sonra değişmez (ör. WorldCover v200, kapanmış bir
            yılın FIRMS arşivi). Daha önce arşivlenmişse yeniden indirilmez.
    """

    file_name: str
    locator: str
    optional: bool = False
    immutable: bool = False

    def __post_init__(self) -> None:
        name = PurePosixPath(self.file_name)
        if name.name != self.file_name or self.file_name in {"", ".", ".."}:
            raise ValueError(f"Dosya adı klasör içeremez: {self.file_name!r}")
        if not self.locator:
            raise ValueError(f"{self.file_name}: konum (locator) boş olamaz.")


@dataclass(frozen=True, slots=True)
class ArchiveEntry:
    """Arşive alınmış bir dosyanın kaydı (``data_versions`` tablosunun bir satırı).

    ``file_path`` veri klasörüne GÖRELİDİR (``raw/osm/2026-10-30/turkey.osm.pbf``); böylece
    kayıt hem konteynerde hem bilgisayarda aynı dosyayı gösterir.
    """

    source: str
    file_path: PurePosixPath
    downloaded_at: datetime
    checksum: str
    license: str

    def __post_init__(self) -> None:
        if self.file_path.is_absolute():
            raise ValueError("Arşiv yolu veri klasörüne göreli olmalı.")
        if self.downloaded_at.tzinfo is None:
            raise ValueError("İndirme zamanı saat dilimi içermeli.")


@dataclass(frozen=True, slots=True)
class ArchiveReport:
    """Bir kaynağın arşivlenmesinin sonucu."""

    source: str
    archived: tuple[ArchiveEntry, ...] = ()
    duplicates: tuple[str, ...] = ()  # İçeriği zaten arşivde olan dosyalar (kopya saklanmadı).
    missing: tuple[str, ...] = field(default=())  # Uzak sunucuda bulunmayan isteğe bağlı dosyalar.
    failures: tuple[str, ...] = ()  # Alınamayan zorunlu dosyalar ve nedenleri.

    @property
    def is_empty(self) -> bool:
        """Hiçbir dosya arşive girmedi ve hiçbiri zaten arşivde değil mi?"""
        return not self.archived and not self.duplicates

    @property
    def succeeded(self) -> bool:
        """Tüm zorunlu dosyalar alındı mı?"""
        return not self.failures
