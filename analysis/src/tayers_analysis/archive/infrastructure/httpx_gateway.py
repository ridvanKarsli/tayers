"""HTTP adaptörü (httpx): ``FileDownloader``, ``RemoteReader`` ve ``RemoteProbe`` portları.

İndirme güvenliği:

* Sıkıştırmasız gövde istenir (``Accept-Encoding: identity``) ve ham baytlar yazılır; böylece
  devam ettirme ofseti sunucunun saydığı baytlarla aynıdır.
* Yarım dosya ``.part`` adında, sunucunun sürüm işareti (ETag / Last-Modified) ``.part.validator``
  adında tutulur. Devam isteği ``If-Range`` ile gönderilir: dosya sunucuda değiştiyse sunucu
  tam dosyayı yollar ve indirme baştan yapılır (iki sürüm asla birleşmez).
* ``206`` yanıtının ``Content-Range`` başlangıcı yerel ofsetle, bitirilen dosyanın boyutu
  sunucunun bildirdiği boyutla karşılaştırılır.
* Dosya, varsa doğrulayıcıdan (ör. MD5) geçtikten SONRA hedef adına taşınır.
* Geçici hatalar (bağlantı kopması, 429, 5xx) artan beklemeyle yeniden denenir.
* Hata mesajlarında, composition root'un bildirdiği gizli değerler (API anahtarları) gizlenir.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Final

import httpx

from tayers_analysis.archive.application.ports import FileVerifier
from tayers_analysis.shared.application.errors import (
    DownloadError,
    IntegrityError,
    RateLimitedError,
    RemoteFileNotFoundError,
    UnexpectedResponseError,
)

USER_AGENT: Final = "TAYERS-veri-arsivi/0.1"


_CHUNK_BYTES: Final = 1 << 20


_HTTP_NOT_FOUND: Final = 404


_HTTP_RANGE_NOT_SATISFIABLE: Final = 416


_HTTP_PARTIAL_CONTENT: Final = 206


_HTTP_TOO_MANY_REQUESTS: Final = 429


_HTTP_SERVER_ERROR: Final = 500


_CONTENT_RANGE: Final = re.compile(r"^bytes (\d+)-(\d+)/(\d+|\*)$")


_IDENTITY: Final = {"", "identity"}


def create_http_client(timeout_s: float = 60.0) -> httpx.Client:
    """Varsayılan ayarlarla HTTP istemcisi (yönlendirmeleri izler)."""
    return httpx.Client(
        timeout=httpx.Timeout(timeout_s, connect=15.0),
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    )


class _RetryableError(Exception):
    """Yeniden denenebilecek geçici hata (yalnızca bu modülün içinde kullanılır)."""


class _TooManyRequestsError(_RetryableError):
    """HTTP 429: denemeler biterse çağırana ``RateLimitedError`` olarak bildirilir."""


_MEGABYTE: Final = 1 << 20


class HttpxGateway:
    """İndirme, okuma ve varlık sorgusu için tek HTTP geçidi."""

    def __init__(  # noqa: PLR0913 - ayarlar; çoğu varsayılanla kullanılır
        self,
        client: httpx.Client,
        attempts: int = 4,
        backoff_s: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
        secrets: Iterable[str] = (),
        *,
        progress: Callable[[str], None] | None = None,
        progress_step_bytes: int = 100 * _MEGABYTE,
    ) -> None:
        self._progress = progress
        self._progress_step = progress_step_bytes
        if attempts < 1:
            raise ValueError("attempts en az 1 olmalı.")
        self._client = client
        self._attempts = attempts
        self._backoff_s = backoff_s
        self._sleep = sleep
        self._secrets = tuple(secret for secret in secrets if secret)

    # -- RemoteReader / RemoteProbe ------------------------------------------------------

    def get_json(self, url: str) -> object:
        """JSON yanıtını çözümler."""
        response = self._with_retries(url, lambda: self._checked(url, self._client.get(url)))
        try:
            return response.json()
        except ValueError as error:
            raise DownloadError(f"Yanıt geçerli JSON değil: {self.redact(url)}") from error

    def get_text(self, url: str) -> str:
        """Metin yanıtını döndürür."""
        return self._with_retries(url, lambda: self._checked(url, self._client.get(url))).text

    def exists(self, url: str) -> bool:
        """``HEAD`` isteğiyle dosyanın varlığını sorar."""
        try:
            self._with_retries(url, lambda: self._checked(url, self._client.head(url)))
        except RemoteFileNotFoundError:
            return False
        return True

    # -- FileDownloader ------------------------------------------------------------------

    def download(self, url: str, destination: Path, verify: FileVerifier | None = None) -> None:
        """İndirir, gerekirse sürdürür, doğrular ve ancak sonra hedef adına taşır."""
        partial = _Partial(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        self._with_retries(url, lambda: self._download_once(url, partial))
        if verify is not None:
            try:
                verify(partial.data)
            except IntegrityError:
                partial.discard()
                raise
        partial.data.replace(destination)
        partial.validator.unlink(missing_ok=True)

    def redact(self, text: str) -> str:
        """Metindeki gizli değerleri ``***`` ile değiştirir."""
        for secret in self._secrets:
            text = text.replace(secret, "***")
        return text

    # -- İç işler -------------------------------------------------------------------------

    def _download_once(self, url: str, partial: _Partial) -> None:
        offset, validator = partial.resumable_state()
        headers = {"Accept-Encoding": "identity"}
        if offset:
            headers |= {"Range": f"bytes={offset}-", "If-Range": validator}
        with self._client.stream("GET", url, headers=headers) as response:
            if response.status_code == _HTTP_RANGE_NOT_SATISFIABLE:
                partial.discard()
                raise _RetryableError("Yarım dosya sunucuyla uyuşmadı; baştan indiriliyor.")
            self._checked(url, response)
            resuming = response.status_code == _HTTP_PARTIAL_CONTENT
            if resuming:
                _require_range_start(response, offset, partial)
            expected_total = _expected_total(response, offset if resuming else 0)
            partial.remember_validator(response.headers)
            reporter = _DownloadProgress(
                partial.data.name.removesuffix(".part"),
                offset if resuming else 0,
                expected_total,
                self._progress,
                self._progress_step,
            )
            with partial.data.open("ab" if resuming else "wb") as sink:
                for chunk in _body(response):
                    sink.write(chunk)
                    reporter.advance(len(chunk))
        if expected_total is not None and partial.size() != expected_total:
            raise _RetryableError(f"Eksik indi ({partial.size()}/{expected_total} bayt).")

    def _checked(self, url: str, response: httpx.Response) -> httpx.Response:
        status = response.status_code
        if status == _HTTP_NOT_FOUND:
            raise RemoteFileNotFoundError(f"Sunucuda bulunamadı: {self.redact(url)}")
        if status == _HTTP_TOO_MANY_REQUESTS:
            raise _TooManyRequestsError(f"İstek sınırı aşıldı ({status})")
        if status >= _HTTP_SERVER_ERROR:
            raise _RetryableError(f"Geçici sunucu hatası ({status})")
        if not response.is_success:
            explanation = self._explanation(response)
            suffix = f" — {explanation}" if explanation else ""
            raise UnexpectedResponseError(
                f"Beklenmeyen yanıt ({status}): {self.redact(url)}{suffix}", status, explanation
            )
        return response

    def _explanation(self, response: httpx.Response) -> str:
        """Hata yanıtının ilk satırı (sunucunun açıklaması); teşhis için, gizlenmiş."""
        try:
            first_line = response.read().decode("utf-8", "replace").strip().splitlines()[0]
        except (httpx.HTTPError, IndexError):
            return ""
        return self.redact(first_line[:160])

    def _with_retries[T](self, url: str, action: Callable[[], T]) -> T:
        last_error: Exception | None = None
        for attempt in range(1, self._attempts + 1):
            try:
                return action()
            except (_RetryableError, httpx.TransportError) as error:
                last_error = error
                if attempt < self._attempts:
                    self._sleep(self._backoff_s * 2 ** (attempt - 1))
        problem = self.redact(str(last_error) or type(last_error).__name__)
        message = f"{self._attempts} denemede alınamadı: {self.redact(url)} ({problem})"
        if isinstance(last_error, _TooManyRequestsError):
            raise RateLimitedError(message)
        raise DownloadError(message)


class _DownloadProgress:
    """Büyük indirmede her ``step`` baytta bir satır yazar (zamanlayıcı günlüğü sessiz kalmasın)."""

    def __init__(
        self,
        name: str,
        start: int,
        total: int | None,
        report: Callable[[str], None] | None,
        step: int,
    ) -> None:
        self._name = name
        self._done = start
        self._total = total
        self._report = report
        self._step = step
        self._next = (start // step + 1) * step

    def advance(self, size: int) -> None:
        self._done += size
        if self._report is None or self._done < self._next:
            return
        total = f"/{self._total // _MEGABYTE}" if self._total else ""
        self._report(f"{self._name}: {self._done // _MEGABYTE}{total} MB indi")
        self._next = (self._done // self._step + 1) * self._step


class _Partial:
    """Yarım indirme: veri dosyası ve sunucu sürüm işareti."""

    def __init__(self, destination: Path) -> None:
        self.data = destination.with_name(destination.name + ".part")
        self.validator = destination.with_name(destination.name + ".part.validator")

    def resumable_state(self) -> tuple[int, str]:
        """(ofset, sürüm işareti). İşaret yoksa güvenle sürdürülemez: ofset 0 döner."""
        if self.data.exists() and self.validator.exists():
            return self.data.stat().st_size, self.validator.read_text(encoding="utf-8")
        return 0, ""

    def remember_validator(self, headers: httpx.Headers) -> None:
        validator = headers.get("ETag") or headers.get("Last-Modified")
        if validator:
            self.validator.write_text(validator, encoding="utf-8")
        else:
            self.validator.unlink(missing_ok=True)

    def size(self) -> int:
        return self.data.stat().st_size

    def discard(self) -> None:
        self.data.unlink(missing_ok=True)
        self.validator.unlink(missing_ok=True)


def _body(response: httpx.Response) -> Iterator[bytes]:
    """Sıkıştırmasız yanıtta ham baytlar; sunucu yine de sıkıştırdıysa çözülmüş baytlar."""
    encoding = response.headers.get("Content-Encoding", "").strip().lower()
    if encoding in _IDENTITY:
        return response.iter_raw(_CHUNK_BYTES)
    return response.iter_bytes(_CHUNK_BYTES)


def _require_range_start(response: httpx.Response, offset: int, partial: _Partial) -> None:
    match = _CONTENT_RANGE.match(response.headers.get("Content-Range", ""))
    if match is None or int(match.group(1)) != offset:
        partial.discard()
        raise _RetryableError("Sunucu farklı bir aralık gönderdi; baştan indiriliyor.")


def _expected_total(response: httpx.Response, offset: int) -> int | None:
    """Bitince yerel dosyanın olması gereken boyutu (sıkıştırılmış yanıtta bilinemez)."""
    if response.headers.get("Content-Encoding", "").strip().lower() not in _IDENTITY:
        return None
    match = _CONTENT_RANGE.match(response.headers.get("Content-Range", ""))
    if match is not None and match.group(3) != "*":
        return int(match.group(3))
    length = response.headers.get("Content-Length")
    return offset + int(length) if length and length.isdigit() else None
