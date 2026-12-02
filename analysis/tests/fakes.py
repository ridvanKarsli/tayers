"""Testlerde kullanılan sahte port uygulamaları (gerçek ağ ve veritabanı olmadan)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from tayers_analysis.archive.application.ports import FileVerifier
from tayers_analysis.archive.domain.archive import ArchiveEntry, PlannedFile
from tayers_analysis.shared.application.errors import RemoteFileNotFoundError


class FixedClock:
    """Elle ilerletilebilen sabit saat."""

    def __init__(self, at: datetime = datetime(2026, 10, 30, 12, 0, tzinfo=UTC)) -> None:
        self.at = at

    def now(self) -> datetime:
        return self.at

    def advance(self, days: int) -> None:
        self.at += timedelta(days=days)


@dataclass
class InMemoryRegistry:
    """``data_versions`` tablosunun bellek içi karşılığı."""

    entries: list[ArchiveEntry] = field(default_factory=list)

    concurrent_winner: ArchiveEntry | None = None  # Eşzamanlı başka bir çalıştırmayı taklit eder.

    def find_path_by_checksum(self, source: str, checksum: str) -> str | None:
        for entry in self.entries:
            if entry.source == source and entry.checksum == checksum:
                return str(entry.file_path)
        return None

    def find_latest_path_by_name(self, source: str, file_name: str) -> str | None:
        matches = [e for e in self.entries if e.source == source and e.file_path.name == file_name]
        return str(matches[-1].file_path) if matches else None

    def record(self, entry: ArchiveEntry) -> bool:
        if self.concurrent_winner is not None:
            self.entries.append(self.concurrent_winner)
            self.concurrent_winner = None
            return False
        self.entries.append(entry)
        return True


class StaticSource:
    """İçeriği önceden bilinen dosyalardan oluşan kaynak. ``None`` içerik = sunucuda yok."""

    license = "Test lisansı"
    description = "Test kaynağı"

    def __init__(
        self,
        files: dict[str, bytes | None],
        source_id: str = "test",
        optional: frozenset[str] = frozenset(),
        immutable: frozenset[str] = frozenset(),
        failing: dict[str, Exception] | None = None,
    ) -> None:
        self.source_id = source_id
        self._files = files
        self._optional = optional
        self._immutable = immutable
        self._failing = failing or {}
        self.fetch_calls: list[str] = []

    def plan(self) -> Sequence[PlannedFile]:
        return [
            PlannedFile(
                file_name=name,
                locator=f"https://test/{name}",
                optional=name in self._optional,
                immutable=name in self._immutable,
            )
            for name in self._files
        ]

    def fetch(self, planned: PlannedFile, destination: Path) -> None:
        self.fetch_calls.append(planned.file_name)
        if planned.file_name in self._failing:
            raise self._failing[planned.file_name]
        content = self._files[planned.file_name]
        if content is None:
            raise RemoteFileNotFoundError(planned.file_name)
        destination.write_bytes(content)


class FakeRemote:
    """``RemoteReader`` ve ``FileDownloader`` portlarının sahtesi."""

    def __init__(
        self,
        json: dict[str, object] | None = None,
        text: dict[str, str] | None = None,
        files: dict[str, bytes] | None = None,
        existing: set[str] | None = None,
    ) -> None:
        self.json = json or {}
        self.text = text or {}
        self.files = files or {}
        self.existing = existing or set()
        self.requested: list[str] = []

    def get_json(self, url: str) -> object:
        self.requested.append(url)
        return self.json[url]

    def get_text(self, url: str) -> str:
        self.requested.append(url)
        return self.text[url]

    def exists(self, url: str) -> bool:
        return url in self.existing

    def download(self, url: str, destination: Path, verify: FileVerifier | None = None) -> None:
        """Gerçek indirici gibi: önce .part'a yazar, doğrular, sonra hedef adına taşır."""
        self.requested.append(url)
        if url not in self.files:
            raise RemoteFileNotFoundError(url)
        part = destination.with_name(destination.name + ".part")
        part.write_bytes(self.files[url])
        if verify is not None:
            try:
                verify(part)
            except Exception:
                part.unlink()
                raise
        part.replace(destination)


TODAY = date(2026, 10, 30)


@dataclass
class SourceGuardSpy:
    """``SourceGuard`` sahtesi: kaç kez çağrıldığını sayar (D-080)."""

    calls: int = 0

    def ensure_current(self) -> None:
        self.calls += 1
