"""NASA FIRMS yangın noktaları: standart (SP) arşiv ve hızlı (NRT) ürünler (D-031, D-083).

Resmî alan API'si kullanılır: ``{api}/{MAP_KEY}/{ÜRÜN}/{batı,güney,doğu,kuzey}/{GÜN}/{YYYY-AA-GG}``.

* Planlama FIRMS'in veri kapsamı yanıtıyla başlar (``data_availability``: ürün başına ilk ve son
  gün). SP yılları ve SP'nin bittiği yerden bugüne NRT ayları bu yanıttan hesaplanır; ayarlarda
  yıl yazılmaz (bkz. ``archive.domain.firms``). Yanıtın kendisi de arşivlenir: yükleme, SP ile NRT
  arasındaki sınırı aynı yanıttan okur.
* API istek başına en fazla 5 gün döndürür; bir dönemin istekleri tek CSV'de birleşir, başlık bir
  kez yazılır.
* Her parçadan sonra ilerleme ``.progress`` dosyasına yazılır: kesilen indirme aynı gün yeniden
  çalıştırılınca kaldığı parçadan sürer, bir hata dönemin tamamını çöpe atmaz.
* İstek sayısı alanın büyüklüğüne değil gün sayısına bağlıdır; bu yüzden FIRMS çalışma
  alanıyla değil, ayrı ve geniş bir alanla (Türkiye) indirilir (DECISIONS D-031).
* İstek sınırı (5000 "işlem" / 10 dk; büyük alan ve gün sayısı birden çok işlem sayılır)
  aşılırsa FIRMS düz metin bir uyarı, HTTP 429 ya da açıklamasında "limit" geçen HTTP 400
  döndürür; pencere dolana kadar beklenip aynı parça yeniden istenir.
* Tamamlanmış dönemler değişmez sayılır ve bir kez arşivlendikten sonra yeniden indirilmez.
* MAP_KEY ücretsizdir; URL'de taşındığı için hata mesajlarında gizlenir (bkz. composition).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Final

from tayers_analysis.archive.application.ports import RemoteReader
from tayers_analysis.archive.domain.archive import PlannedFile
from tayers_analysis.archive.domain.firms import (
    AVAILABILITY_FILE_NAME,
    FirmsAvailability,
    FirmsPeriod,
    chunks,
    near_real_time_periods,
    parse_availability,
    standard_periods,
)
from tayers_analysis.shared.application.config import FirmsConfig
from tayers_analysis.shared.application.errors import (
    ConfigurationError,
    DownloadError,
    RateLimitedError,
    UnexpectedResponseError,
)
from tayers_analysis.shared.domain.geo import BoundingBox

_CSV_HEADER_MARKER: Final = "latitude"


_RATE_LIMIT_MARKER: Final = "limit"


_AVAILABILITY_HEADER_MARKER: Final = "data_id"


_AVAILABILITY_LOCATOR: Final = "availability"


_LIMIT_MESSAGE: Final = (
    "FIRMS istek sınırı aşıldı ve beklemeye rağmen açılmadı; bir süre sonra aynı "
    "komutu yeniden çalıştırın (kaldığı yerden devam eder)."
)


MAP_KEY_HELP: Final = (
    "FIRMS için ücretsiz MAP_KEY gerekir: https://firms.modaps.eosdis.nasa.gov/api/map_key/ "
    "adresinden e-postanızla alın ve .env dosyasındaki TAYERS_FIRMS_MAP_KEY değerine yazın."
)


class _RateLimitedError(Exception):
    """FIRMS istek sınırı aşıldı (yalnızca bu modülün içinde)."""


class FirmsSource:
    """Ürün ve dönem başına bir CSV dosyası üreten kaynak."""

    source_id = "firms"
    license = "NASA açık veri"
    description = "NASA FIRMS yangın noktaları (MODIS, VIIRS; standart ve hızlı ürünler)"

    def __init__(
        self,
        config: FirmsConfig,
        reader: RemoteReader,
        map_key: str | None,
        sleep: Callable[[float], None] = time.sleep,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self._progress = progress
        self._config = config
        self._area: BoundingBox = config.area.bbox.to_domain()
        self._reader = reader
        self._map_key = map_key
        self._sleep = sleep
        self._availability_text: str | None = None
        self._periods: dict[str, FirmsPeriod] = {}

    def plan(self) -> Sequence[PlannedFile]:
        """Veri kapsamı dosyası ve ürün × dönem dosyaları. MAP_KEY yoksa açıklayıcı hata verir."""
        map_key = self._require_map_key()
        text = self._fetch_text(self._availability_url(map_key))
        try:
            availability = parse_availability(text)
        except ValueError as error:
            raise DownloadError(str(error)) from error
        self._availability_text = text
        self._periods = {
            f"{period.product}/{period.label}": period for period in self._all_periods(availability)
        }
        area = self._config.area.label
        return [
            PlannedFile(AVAILABILITY_FILE_NAME, locator=_AVAILABILITY_LOCATOR, immutable=False),
            *(
                PlannedFile(period.file_name(area), locator=locator, immutable=period.complete)
                for locator, period in self._periods.items()
            ),
        ]

    def _all_periods(self, availability: FirmsAvailability) -> list[FirmsPeriod]:
        periods: list[FirmsPeriod] = []
        for product in self._config.products:
            standard = availability.of(product.id)
            periods += standard_periods(product.id, product.first_year, standard)
            if product.near_real_time is not None:
                periods += near_real_time_periods(
                    product.near_real_time,
                    standard.last if standard else None,
                    availability.of(product.near_real_time),
                )
        return periods

    def fetch(self, planned: PlannedFile, destination: Path) -> None:
        """Dönemin parçalarını indirip tek CSV'de birleştirir; kesilirse kaldığı yerden sürer."""
        map_key = self._require_map_key()
        if planned.locator == _AVAILABILITY_LOCATOR:
            if self._availability_text is None:  # pragma: no cover - plan() her zaman önce gelir
                raise DownloadError("FIRMS veri kapsamı planlanmadan istendi.")
            destination.write_text(self._availability_text, encoding="utf-8")
            return
        period = self._periods[planned.locator]
        progress = _Progress(destination)
        resume_from = progress.next_start()
        with progress.part.open("a", encoding="utf-8", newline="") as sink:
            for start, days in chunks(period.days, self._config.day_range):
                if resume_from is not None and start < resume_from:
                    continue
                header, rows = self._fetch_chunk(self._url(map_key, period.product, start, days))
                if header and not progress.has_header():
                    sink.write(header + "\n")
                sink.writelines(row + "\n" for row in rows)
                sink.flush()
                progress.completed_until(start + timedelta(days=days))
                self._sleep(self._config.request_pause_s)
        progress.finish()

    def _fetch_text(self, url: str) -> str:
        for attempt in range(self._config.rate_limit_retries + 1):
            try:
                return _not_limited(self._get_text(url))
            except (_RateLimitedError, RateLimitedError):
                if attempt == self._config.rate_limit_retries:
                    break
                self._wait_for_limit()
        raise DownloadError(_LIMIT_MESSAGE)

    def _fetch_chunk(self, url: str) -> tuple[str | None, list[str]]:
        for attempt in range(self._config.rate_limit_retries + 1):
            try:
                return _split_csv(self._get_text(url))
            except (_RateLimitedError, RateLimitedError):
                if attempt == self._config.rate_limit_retries:
                    break
                self._wait_for_limit()
        raise DownloadError(_LIMIT_MESSAGE)

    def _wait_for_limit(self) -> None:
        minutes = self._config.rate_limit_wait_s / 60
        self._progress(f"FIRMS istek sınırı doldu; {minutes:.0f} dakika bekleniyor")
        self._sleep(self._config.rate_limit_wait_s)

    def _get_text(self, url: str) -> str:
        try:
            return self._reader.get_text(url)
        except UnexpectedResponseError as error:
            if _RATE_LIMIT_MARKER in error.explanation.lower():
                raise _RateLimitedError(error.explanation) from error
            raise

    def _url(self, map_key: str, product: str, start: date, days: int) -> str:
        api = self._config.api_url.rstrip("/")
        return f"{api}/{map_key}/{product}/{self._area.as_csv()}/{days}/{start.isoformat()}"

    def _availability_url(self, map_key: str) -> str:
        return f"{self._config.availability_url.rstrip('/')}/{map_key}/ALL"

    def _require_map_key(self) -> str:
        if not self._map_key:
            raise ConfigurationError(MAP_KEY_HELP)
        return self._map_key


class _Progress:
    """Yarım dönem dosyası (``.part``) ve tamamlanan son günü tutan ``.progress`` dosyası."""

    def __init__(self, destination: Path) -> None:
        self._destination = destination
        self.part = destination.with_name(destination.name + ".part")
        self._marker = destination.with_name(destination.name + ".progress")

    def next_start(self) -> date | None:
        """Kaldığı yer. İlerleme kaydı yoksa yarım dosya güvenilmez: baştan başlanır."""
        if self.part.exists() and self._marker.exists():
            return date.fromisoformat(self._marker.read_text(encoding="utf-8").strip())
        self.part.unlink(missing_ok=True)
        return None

    def has_header(self) -> bool:
        return self.part.exists() and self.part.stat().st_size > 0

    def completed_until(self, next_start: date) -> None:
        self._marker.write_text(next_start.isoformat(), encoding="utf-8")

    def finish(self) -> None:
        self.part.replace(self._destination)
        self._marker.unlink(missing_ok=True)


def _not_limited(text: str) -> str:
    """Düz metin istek sınırı uyarısını ayırır (veri kapsamı yanıtı için)."""
    first = next((line for line in text.splitlines() if line.strip()), "")
    if _AVAILABILITY_HEADER_MARKER not in first and _RATE_LIMIT_MARKER in first.lower():
        raise _RateLimitedError(first)
    return text


def _split_csv(text: str) -> tuple[str | None, list[str]]:
    """FIRMS yanıtını başlık ve satırlara ayırır.

    CSV yerine düz metin gelirse: istek sınırı uyarısıysa beklenir, değilse (ör. geçersiz
    anahtar) hata verilir.
    """
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return None, []
    if _CSV_HEADER_MARKER in lines[0]:
        return lines[0], lines[1:]
    if _RATE_LIMIT_MARKER in lines[0].lower():
        raise _RateLimitedError(lines[0])
    raise DownloadError(f"FIRMS beklenen CSV yerine şunu döndürdü: {lines[0][:120]!r}")
