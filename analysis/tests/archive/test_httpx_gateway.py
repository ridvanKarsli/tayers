"""HTTP geçidi, httpx'in sahte taşıyıcısıyla (MockTransport) test edilir; ağa çıkılmaz.

``FakeServer`` gerçek sunucuların "zor" davranışlarını taklit eder: gzip sıkıştırma, Range'i
yok sayma, yanlış aralık gönderme, dosyanın indirme ortasında değişmesi, eksik gövde.
"""

import gzip
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import pytest

from tayers_analysis.archive.infrastructure.httpx_gateway import HttpxGateway
from tayers_analysis.shared.application.errors import (
    DownloadError,
    IntegrityError,
    RateLimitedError,
    RemoteFileNotFoundError,
)

CONTENT = b"0123456789" * 1000
URL = "https://veri.test/dosya.bin"


def _streamed(
    status: int, body: bytes = b"", headers: dict[str, str] | None = None
) -> httpx.Response:
    """Gerçek ağdaki gibi henüz okunmamış (akış) yanıt; Content-Length gerçek gövdeyle aynıdır."""
    all_headers = {"Content-Length": str(len(body))} | (headers or {})
    return httpx.Response(status, stream=httpx.ByteStream(body), headers=all_headers)


@dataclass
class FakeServer:
    """Range ve If-Range destekleyen, davranışı ayarlanabilen sahte dosya sunucusu."""

    content: bytes = CONTENT
    etag: str | None = '"v1"'
    gzip_anyway: bool = False  # identity istense de sıkıştırır
    ignore_range: bool = False
    wrong_range_start: bool = False
    truncate_once: bool = False  # ilk yanıtta gövdenin yarısını gönderir
    requests: list[httpx.Request] = field(default_factory=list)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        headers = {"ETag": self.etag} if self.etag else {}
        if self.gzip_anyway:
            return _streamed(
                200, gzip.compress(self.content), headers | {"Content-Encoding": "gzip"}
            )
        requested = request.headers.get("Range")
        if_range = request.headers.get("If-Range")
        if requested and not self.ignore_range and if_range == self.etag:
            start = int(requested.removeprefix("bytes=").rstrip("-"))
            if self.wrong_range_start:
                start = 0
            body = self.content[start:]
            headers |= {
                "Content-Range": f"bytes {start}-{len(self.content) - 1}/{len(self.content)}"
            }
            return _streamed(206, body, headers)
        if self.truncate_once:
            self.truncate_once = False
            half = self.content[: len(self.content) // 2]
            return _streamed(200, half, headers | {"Content-Length": str(len(self.content))})
        return _streamed(200, self.content, headers)


def _gateway(
    handler: Callable[[httpx.Request], httpx.Response],
    attempts: int = 3,
    secrets: tuple[str, ...] = (),
) -> tuple[HttpxGateway, list[float]]:
    waits: list[float] = []
    client = httpx.Client(transport=httpx.MockTransport(handler))
    gateway = HttpxGateway(
        client, attempts=attempts, backoff_s=1.0, sleep=waits.append, secrets=secrets
    )
    return gateway, waits


def _leave_partial(folder: Path, data: bytes, validator: str | None) -> None:
    (folder / "dosya.bin.part").write_bytes(data)
    if validator is not None:
        (folder / "dosya.bin.part.validator").write_text(validator, encoding="utf-8")


class TestDownload:
    def test_large_download_reports_progress(self, tmp_path: Path) -> None:
        server = FakeServer(content=b"x" * (3 << 20))
        messages: list[str] = []
        client = httpx.Client(transport=httpx.MockTransport(server.handle))
        gateway = HttpxGateway(client, progress=messages.append, progress_step_bytes=1 << 20)

        gateway.download(URL, tmp_path / "turkey.osm.pbf")

        assert messages == [
            "turkey.osm.pbf: 1/3 MB indi",
            "turkey.osm.pbf: 2/3 MB indi",
            "turkey.osm.pbf: 3/3 MB indi",
        ]

    def test_writes_complete_file_and_leaves_no_partials(self, tmp_path: Path) -> None:
        server = FakeServer()
        gateway, _ = _gateway(server.handle)

        gateway.download(URL, tmp_path / "a" / "dosya.bin")

        assert (tmp_path / "a" / "dosya.bin").read_bytes() == CONTENT
        assert sorted(p.name for p in (tmp_path / "a").iterdir()) == ["dosya.bin"]
        assert server.requests[0].headers["Accept-Encoding"] == "identity"

    def test_resumes_with_range_and_if_range_when_validator_is_known(self, tmp_path: Path) -> None:
        server = FakeServer()
        _leave_partial(tmp_path, CONTENT[:4000], '"v1"')
        gateway, _ = _gateway(server.handle)

        gateway.download(URL, tmp_path / "dosya.bin")

        assert server.requests[0].headers["Range"] == "bytes=4000-"
        assert server.requests[0].headers["If-Range"] == '"v1"'
        assert (tmp_path / "dosya.bin").read_bytes() == CONTENT

    def test_file_changed_on_server_is_downloaded_from_scratch(self, tmp_path: Path) -> None:
        server = FakeServer(content=b"yeni surum" * 500, etag='"v2"')
        _leave_partial(tmp_path, CONTENT[:4000], '"v1"')
        gateway, _ = _gateway(server.handle)

        gateway.download(URL, tmp_path / "dosya.bin")

        assert (tmp_path / "dosya.bin").read_bytes() == b"yeni surum" * 500

    def test_partial_without_validator_is_not_trusted(self, tmp_path: Path) -> None:
        server = FakeServer()
        _leave_partial(tmp_path, b"kim bilir ne", None)
        gateway, _ = _gateway(server.handle)

        gateway.download(URL, tmp_path / "dosya.bin")

        assert "Range" not in server.requests[0].headers
        assert (tmp_path / "dosya.bin").read_bytes() == CONTENT

    def test_restarts_when_server_ignores_range(self, tmp_path: Path) -> None:
        _leave_partial(tmp_path, CONTENT[:4000], '"v1"')
        gateway, _ = _gateway(FakeServer(ignore_range=True).handle)

        gateway.download(URL, tmp_path / "dosya.bin")

        assert (tmp_path / "dosya.bin").read_bytes() == CONTENT

    def test_wrong_content_range_discards_partial_and_retries(self, tmp_path: Path) -> None:
        server = FakeServer(wrong_range_start=True)
        _leave_partial(tmp_path, CONTENT[:4000], '"v1"')
        gateway, waits = _gateway(server.handle)

        gateway.download(URL, tmp_path / "dosya.bin")

        assert (tmp_path / "dosya.bin").read_bytes() == CONTENT
        assert waits == [1.0]
        assert "Range" not in server.requests[1].headers

    def test_gzip_despite_identity_is_decoded_not_stored_compressed(self, tmp_path: Path) -> None:
        gateway, _ = _gateway(FakeServer(gzip_anyway=True).handle)

        gateway.download(URL, tmp_path / "dosya.bin")

        assert (tmp_path / "dosya.bin").read_bytes() == CONTENT

    def test_truncated_body_is_detected_and_retried(self, tmp_path: Path) -> None:
        server = FakeServer(truncate_once=True)
        gateway, waits = _gateway(server.handle)

        gateway.download(URL, tmp_path / "dosya.bin")

        assert (tmp_path / "dosya.bin").read_bytes() == CONTENT
        assert waits == [1.0]

    def test_discards_partial_on_416_and_starts_over(self, tmp_path: Path) -> None:
        responses = iter([_streamed(416), _streamed(200, CONTENT)])
        _leave_partial(tmp_path, b"x" * 99999, '"v1"')
        gateway, _ = _gateway(lambda _: next(responses))

        gateway.download(URL, tmp_path / "dosya.bin")

        assert (tmp_path / "dosya.bin").read_bytes() == CONTENT

    def test_verification_runs_before_the_file_gets_its_final_name(self, tmp_path: Path) -> None:
        seen: list[str] = []
        gateway, _ = _gateway(FakeServer().handle)

        gateway.download(URL, tmp_path / "dosya.bin", verify=lambda p: seen.append(p.name))

        assert seen == ["dosya.bin.part"]

    def test_failed_verification_deletes_everything(self, tmp_path: Path) -> None:
        def reject(_: Path) -> None:
            raise IntegrityError("MD5 uyuşmadı")

        gateway, _ = _gateway(FakeServer().handle)

        with pytest.raises(IntegrityError):
            gateway.download(URL, tmp_path / "dosya.bin", verify=reject)
        assert list(tmp_path.iterdir()) == []

    def test_retries_transient_errors_with_growing_waits(self, tmp_path: Path) -> None:
        responses = iter([_streamed(503), _streamed(429), _streamed(200, b"ok")])
        gateway, waits = _gateway(lambda _: next(responses))

        gateway.download(URL, tmp_path / "dosya.bin")

        assert (tmp_path / "dosya.bin").read_bytes() == b"ok"
        assert waits == [1.0, 2.0]

    def test_retries_dropped_connections(self, tmp_path: Path) -> None:
        calls = iter([httpx.ConnectError("koptu"), None])

        def handler(request: httpx.Request) -> httpx.Response:
            if (problem := next(calls)) is not None:
                raise problem
            return _streamed(200, b"ok")

        gateway, _ = _gateway(handler)

        gateway.download(URL, tmp_path / "dosya.bin")

        assert (tmp_path / "dosya.bin").read_bytes() == b"ok"

    def test_gives_up_after_all_attempts(self, tmp_path: Path) -> None:
        gateway, waits = _gateway(lambda _: _streamed(500), attempts=2)

        with pytest.raises(DownloadError, match="2 denemede"):
            gateway.download(URL, tmp_path / "dosya.bin")
        assert waits == [1.0]
        assert not (tmp_path / "dosya.bin").exists()

    def test_not_found_is_reported_immediately_without_retry(self, tmp_path: Path) -> None:
        gateway, waits = _gateway(lambda _: _streamed(404))

        with pytest.raises(RemoteFileNotFoundError):
            gateway.download(URL, tmp_path / "dosya.bin")
        assert waits == []

    def test_other_client_errors_are_not_retried(self, tmp_path: Path) -> None:
        gateway, waits = _gateway(lambda _: _streamed(403))

        with pytest.raises(DownloadError, match="403"):
            gateway.download(URL, tmp_path / "dosya.bin")
        assert waits == []

    def test_persistent_429_is_reported_as_rate_limit(self, tmp_path: Path) -> None:
        gateway, waits = _gateway(lambda _: _streamed(429), attempts=2)

        with pytest.raises(RateLimitedError, match="429"):
            gateway.download(URL, tmp_path / "dosya.bin")
        assert waits == [1.0]


class TestReading:
    def test_reads_json_and_text(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith(".json"):
                return httpx.Response(200, json={"a": 1})
            return httpx.Response(200, text="md5  dosya")

        gateway, _ = _gateway(handler)

        assert gateway.get_json("https://veri.test/x.json") == {"a": 1}
        assert gateway.get_text("https://veri.test/x.md5") == "md5  dosya"

    def test_invalid_json_is_a_download_error(self) -> None:
        gateway, _ = _gateway(lambda _: httpx.Response(200, text="<html>"))

        with pytest.raises(DownloadError, match="JSON"):
            gateway.get_json("https://veri.test/x.json")

    def test_exists_uses_head_and_maps_404_to_false(self) -> None:
        methods: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            methods.append(request.method)
            return httpx.Response(404 if "yok" in str(request.url) else 200)

        gateway, _ = _gateway(handler)

        assert gateway.exists("https://veri.test/var.tif")
        assert not gateway.exists("https://veri.test/yok.tif")
        assert methods == ["HEAD", "HEAD"]


def test_constructor_requires_at_least_one_attempt() -> None:
    with pytest.raises(ValueError, match="attempts"):
        HttpxGateway(httpx.Client(), attempts=0)


def test_client_error_shows_the_servers_explanation() -> None:
    gateway, _ = _gateway(lambda _: httpx.Response(403, text="Invalid MAP_KEY.\nayrıntı"))

    with pytest.raises(DownloadError, match=r"403.*Invalid MAP_KEY\.$"):
        gateway.get_text("https://firms.test/api/area/csv")


def test_error_messages_never_contain_configured_secrets() -> None:
    key = "gizli-anahtar-123"
    gateway, _ = _gateway(lambda _: httpx.Response(401), secrets=(key,))

    with pytest.raises(DownloadError) as error:
        gateway.get_text(f"https://firms.test/api/area/csv/{key}/MODIS_SP")

    assert key not in str(error.value)
    assert "/***/MODIS_SP" in str(error.value)
