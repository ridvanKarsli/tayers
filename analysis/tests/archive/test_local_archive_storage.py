import hashlib
from datetime import date
from pathlib import Path, PurePosixPath

from tayers_analysis.archive.infrastructure.local_archive_storage import LocalArchiveStorage

DAY = date(2026, 10, 30)


def test_destination_is_dated_folder_per_source(tmp_path: Path) -> None:
    storage = LocalArchiveStorage(tmp_path)

    path = storage.destination("osm", DAY, "turkey.osm.pbf")

    assert path == tmp_path.resolve() / "raw/osm/2026-10-30/turkey.osm.pbf"
    assert path.parent.is_dir()
    assert storage.relative(path) == PurePosixPath("raw/osm/2026-10-30/turkey.osm.pbf")


def test_partial_downloads_do_not_count_as_existing(tmp_path: Path) -> None:
    storage = LocalArchiveStorage(tmp_path)
    path = storage.destination("osm", DAY, "a.pbf")
    path.with_name("a.pbf.part").write_bytes(b"yarim")

    assert not storage.exists(path)


def test_checksum_is_sha256(tmp_path: Path) -> None:
    storage = LocalArchiveStorage(tmp_path)
    path = storage.destination("osm", DAY, "a.bin")
    path.write_bytes(b"x" * 3_000_000)

    assert storage.checksum(path) == hashlib.sha256(b"x" * 3_000_000).hexdigest()


def test_discard_removes_file_and_now_empty_day_folder(tmp_path: Path) -> None:
    storage = LocalArchiveStorage(tmp_path)
    path = storage.destination("osm", DAY, "a.bin")
    path.write_bytes(b"x")

    storage.discard(path)

    assert not path.parent.exists()
    assert (tmp_path / "raw/osm").is_dir()


def test_discard_keeps_folder_with_other_files(tmp_path: Path) -> None:
    storage = LocalArchiveStorage(tmp_path)
    kept = storage.destination("osm", DAY, "kalan.bin")
    kept.write_bytes(b"k")
    removed = storage.destination("osm", DAY, "silinen.bin")
    removed.write_bytes(b"s")

    storage.discard(removed)

    assert kept.exists()


def test_copy_into_leaves_original_untouched(tmp_path: Path) -> None:
    original = tmp_path / "indirilen.xlsx"
    original.write_bytes(b"excel")
    storage = LocalArchiveStorage(tmp_path / "data")
    target = storage.destination("tuik", DAY, "indirilen.xlsx")

    storage.copy_into(original, target)

    assert target.read_bytes() == b"excel"
    assert original.exists()
    assert not target.with_name("indirilen.xlsx.part").exists()


def test_remove_stale_partials_cleans_previous_days_only(tmp_path: Path) -> None:
    storage = LocalArchiveStorage(tmp_path)
    old_complete = storage.destination("osm", date(2026, 10, 1), "eski.pbf")
    old_complete.write_bytes(b"tam")
    for leftover in ("eski.pbf.part", "eski.pbf.part.validator", "MODIS_SP_2021.csv.progress"):
        old_complete.with_name(leftover).write_bytes(b"y")
    abandoned = storage.destination("osm", date(2026, 10, 2), "terk.pbf").with_name("terk.pbf.part")
    abandoned.write_bytes(b"y")
    today_partial = storage.destination("osm", DAY, "bugun.pbf").with_name("bugun.pbf.part")
    today_partial.write_bytes(b"y")

    storage.remove_stale_partials("osm", DAY)

    assert sorted(p.name for p in old_complete.parent.iterdir()) == ["eski.pbf"]
    assert not abandoned.parent.exists()
    assert today_partial.exists()


def test_remove_stale_partials_ignores_unknown_source(tmp_path: Path) -> None:
    LocalArchiveStorage(tmp_path).remove_stale_partials("hic-yok", DAY)
