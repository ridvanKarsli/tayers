"""Disk payı (D-093)."""

from pathlib import Path

from tayers_analysis.automation.domain.disk import DiskUsage, low_disks
from tayers_analysis.automation.infrastructure.disk_monitor import LocalDiskMonitor

GB = 1024**3


def test_low_disks_are_those_below_the_threshold() -> None:
    docker = DiskUsage("Docker diski", int(4.9 * GB), 40 * GB)
    data = DiskUsage("Veri klasörünün diski", 22 * GB, 229 * GB)

    assert low_disks([docker, data], 5.0) == [docker]
    assert docker.describe() == "Docker diski: 4,9 / 40,0 GB boş"


def test_monitor_counts_each_disk_once_and_skips_missing_paths(tmp_path: Path) -> None:
    usage = LocalDiskMonitor(
        {"Kök": tmp_path, "Aynı disk": tmp_path / ".", "Yok": tmp_path / "yok"}
    ).usage()

    assert [u.label for u in usage] == ["Kök"]
    assert 0 < usage[0].free_bytes <= usage[0].total_bytes
