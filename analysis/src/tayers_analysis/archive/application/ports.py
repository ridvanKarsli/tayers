"""Portlar: application katmanının dış dünyadan beklediği yetenekler.

Her port küçük ve tek amaçlıdır (Interface Segregation). Gerçek uygulamalar
``infrastructure`` katmanındadır; testlerde sahte (fake) uygulamalar kullanılır.
"""

from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Protocol

from tayers_analysis.archive.domain.archive import ArchiveEntry, PlannedFile

# İndirilen dosyayı, hedef adına taşınmadan ÖNCE doğrulayan fonksiyon. Uyuşmazlıkta hata fırlatır.
FileVerifier = Callable[[Path], None]


class FileDownloader(Protocol):
    """Uzak bir dosyayı diske indirir."""

    def download(self, url: str, destination: Path, verify: FileVerifier | None = None) -> None:
        """Dosyayı ``destination`` yoluna indirir.

        Uygulama yarım kalan indirmeyi güvenle sürdürmeli ve dosyayı ancak tamamlanıp
        (varsa) ``verify`` ile doğrulandıktan sonra hedef adına taşımalıdır. Böylece hedef
        adda hiçbir zaman yarım ya da doğrulanmamış dosya bulunmaz.

        Raises:
            RemoteFileNotFoundError: Dosya sunucuda yoksa.
            IntegrityError: Doğrulama başarısızsa (yarım dosya silinir).
            DownloadError: Diğer ağ / sunucu hatalarında.
        """
        ...


class RemoteReader(Protocol):
    """Küçük uzak yanıtları (katalog JSON'u, sağlama toplamı metni, CSV parçası) okur."""

    def get_json(self, url: str) -> object:
        """JSON yanıtını çözümlenmiş olarak döndürür."""
        ...

    def get_text(self, url: str) -> str:
        """Metin yanıtını döndürür."""
        ...


class RemoteProbe(Protocol):
    """Uzak bir dosyanın varlığını indirmeden sorar."""

    def exists(self, url: str) -> bool:
        """Dosya sunucuda var mı?"""
        ...


class ArchiveRegistry(Protocol):
    """Arşive alınan dosyaların kaydını tutar (``data_versions``)."""

    def find_path_by_checksum(self, source: str, checksum: str) -> str | None:
        """Aynı içerik daha önce arşivlendiyse onun yolunu döndürür."""
        ...

    def find_latest_path_by_name(self, source: str, file_name: str) -> str | None:
        """Bu adla arşivlenmiş en son dosyanın yolu (değişmeyen dosyaları atlamak için)."""
        ...

    def record(self, entry: ArchiveEntry) -> bool:
        """Kaydı ekler. Aynı içerik eşzamanlı başka bir çalıştırmayla zaten eklendiyse ``False``."""
        ...


class ArchiveStorage(Protocol):
    """Yerel arşiv klasörü (``data/raw/{kaynak}/{tarih}/``). Dosya sistemi ayrıntısını gizler."""

    def destination(self, source_id: str, day: date, file_name: str) -> Path:
        """Arşivdeki hedef yol; klasörü gerekirse oluşturur."""
        ...

    def exists(self, path: Path) -> bool:
        """Dosya arşivde tamamlanmış hâlde var mı?"""
        ...

    def checksum(self, path: Path) -> str:
        """Dosyanın SHA-256 özeti (onaltılık)."""
        ...

    def relative(self, path: Path) -> PurePosixPath:
        """Veri klasörüne göreli yol (kayıtlarda bu tutulur)."""
        ...

    def discard(self, path: Path) -> None:
        """Gereksiz kopyayı siler; klasör boş kalırsa onu da kaldırır."""
        ...

    def copy_into(self, source_file: Path, destination: Path) -> None:
        """Yerel bir dosyayı arşive kopyalar (elle indirilen kaynaklar için)."""
        ...

    def remove_stale_partials(self, source_id: str, today: date) -> None:
        """Önceki günlerden kalan yarım indirme dosyalarını temizler."""
        ...


class DataSource(Protocol):
    """Bir veri kaynağı (Strategy). Yeni kaynak = bu sözleşmeyi uygulayan yeni sınıf.

    ``plan`` hangi dosyaların arşive gireceğini söyler; ``fetch`` kendi planladığı tek bir
    dosyayı verilen yola eksiksiz yazar. ``PlannedFile.locator`` yalnızca planı üreten
    kaynak tarafından yorumlanır.
    """

    @property
    def source_id(self) -> str:
        """Arşiv klasörü ve ``data_versions.source`` değeri (ör. ``osm``)."""
        ...

    @property
    def license(self) -> str:
        """Verinin lisansı (ör. ``ODbL``)."""
        ...

    @property
    def description(self) -> str:
        """Kullanıcıya gösterilen kısa açıklama."""
        ...

    def plan(self) -> Sequence[PlannedFile]:
        """Arşive alınacak dosyalar."""
        ...

    def fetch(self, planned: PlannedFile, destination: Path) -> None:
        """Planlanan dosyayı ``destination`` yoluna eksiksiz yazar.

        Raises:
            RemoteFileNotFoundError: Dosya kaynakta yoksa.
            DownloadError: Dosya alınamadıysa.
        """
        ...
