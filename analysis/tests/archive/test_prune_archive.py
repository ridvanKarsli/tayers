"""Saklama kuralı (D-084): her dosya adının en yeni kopyaları kalır, kayıtlar iz olarak kalır."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tayers_analysis.archive.application.prune_archive import PruneArchive, StoredCopy
from tayers_analysis.archive.infrastructure.local_archive_storage import LocalArchiveStorage
from tests.fakes import FixedClock


def copy(day: int, name: str = "turkey-latest.osm.pbf") -> StoredCopy:
    return StoredCopy(
        "osm",
        f"raw/osm/2026-10-{day:02d}/{name}",
        f"{day:064d}",
        datetime(2026, 10, day, tzinfo=UTC),
    )


@dataclass
class Copies:
    stored: list[StoredCopy]
    events: list[str] = field(default_factory=list)

    def copies(self, source: str) -> list[StoredCopy]:
        return list(self.stored)

    def mark_removed(self, source: str, checksum: str, at: datetime) -> None:
        self.events.append(f"kayıt:{checksum[-2:]}")


@dataclass
class Files:
    events: list[str]

    def remove(self, file_path: str) -> None:
        self.events.append(f"dosya:{file_path.split('/')[2]}")


def test_keeps_the_newest_copies_of_each_file_name() -> None:
    copies = Copies([copy(27), copy(30), copy(28), copy(29), copy(1, "index.json")])

    removed = PruneArchive(copies, Files(copies.events), FixedClock()).execute("osm", keep=2)

    assert [c.downloaded_at.day for c in removed] == [28, 27]
    # Önce kayıt işaretlenir, sonra dosya silinir.
    assert copies.events == ["kayıt:28", "dosya:2026-10-28", "kayıt:27", "dosya:2026-10-27"]


def test_nothing_to_prune() -> None:
    copies = Copies([copy(30)])

    assert PruneArchive(copies, Files(copies.events), FixedClock()).execute("osm", keep=2) == []
    with pytest.raises(ValueError, match="En az bir"):
        PruneArchive(copies, Files([]), FixedClock()).execute("osm", keep=0)


def test_storage_removes_only_inside_the_raw_archive(tmp_path: Path) -> None:
    storage = LocalArchiveStorage(tmp_path)
    target = storage.destination("osm", datetime(2026, 10, 28).date(), "turkey-latest.osm.pbf")
    target.write_bytes(b"pbf")

    storage.remove("raw/osm/2026-10-28/turkey-latest.osm.pbf")
    storage.remove("raw/osm/2026-10-28/turkey-latest.osm.pbf")  # ikinci kez: sessiz

    assert not target.parent.exists()  # boş gün klasörü de kalktı
    with pytest.raises(ValueError, match="Arşiv dışında"):
        storage.remove("../etc/passwd")
