"""Application katmanı hataları.

Port uygulamaları (adaptörler) kendi teknik hatalarını (ör. psycopg hataları)
bu hatalara çevirir. Böylece üst katmanlar hangi veritabanı sürücüsünün
kullanıldığını bilmek zorunda kalmaz (Dependency Inversion).
"""

from tayers_analysis.shared.domain.errors import TayersError


class DataStoreError(TayersError):
    """Veri deposundan okuma/yazma başarısız olduğunda fırlatılır (ör. yetki)."""


class DataStoreUnavailableError(DataStoreError):
    """Veritabanına hiç bağlanılamadığında fırlatılır."""


class SchemaNotInitializedError(TayersError):
    """Veritabanında henüz hiçbir Flyway migration'ı uygulanmamışsa fırlatılır."""


class ConfigurationError(TayersError):
    """Ayar dosyası okunamadığında ya da kurallara uymadığında fırlatılır."""


class DownloadError(TayersError):
    """Uzak bir dosya ya da yanıt alınamadığında fırlatılır (ağ hatası, sunucu hatası)."""


class UnexpectedResponseError(DownloadError):
    """Sunucu başarısız bir durum koduyla yanıt verdi; açıklamasının ilk satırı saklanır."""

    def __init__(self, message: str, status: int, explanation: str) -> None:
        super().__init__(message)
        self.status = status
        self.explanation = explanation


class RateLimitedError(DownloadError):
    """Sunucu istek sınırının aşıldığını bildirdi (HTTP 429); bir süre beklemek gerekir."""


class RemoteFileNotFoundError(DownloadError):
    """Uzak sunucu dosyanın var olmadığını bildirdiğinde (HTTP 404) fırlatılır."""


class IntegrityError(DownloadError):
    """İndirilen dosya yayıncının sağlama toplamıyla (checksum) uyuşmadığında fırlatılır."""


class UnknownDataSourceError(TayersError):
    """Tanımlı olmayan bir veri kaynağı istendiğinde fırlatılır."""


class InputDataError(TayersError):
    """Girdi dosyası beklenen biçimde değil (ör. TÜİK tablosu, sınır dosyası, OSM kesiti)."""


class OutputWriteError(TayersError):
    """Rapor ya da ara dosya diske yazılamadı."""


class PublishHeldError(TayersError):
    """Yeni sonuç kalite kapısını geçemedi: yazılmadı, yayımlanmış sonuç yerinde kaldı (D-083)."""

    def __init__(self, reasons: list[str]) -> None:
        super().__init__("Kalite kapısı: " + "; ".join(reasons))
        self.reasons = tuple(reasons)
