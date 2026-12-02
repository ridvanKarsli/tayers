"""``DiskMonitor`` portunun yerel dosya sistemi uygulaması (D-093).

Kapsayıcının kök dizini Docker'ın diskindedir (Colima'da veritabanı da aynı sanal diskte durur);
veri klasörü ise bilgisayarın kendi diskine bağlıdır. İkisi ayrı ölçülür. Aynı diske düşen
yollar (aynı ``st_dev``) bir kez sayılır.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Mapping
from pathlib import Path

from tayers_analysis.automation.domain.disk import DiskUsage


class LocalDiskMonitor:
    """Verilen yolların bulunduğu disklerin boş yeri."""

    def __init__(self, paths: Mapping[str, Path]) -> None:
        self._paths = dict(paths)

    def usage(self) -> list[DiskUsage]:
        """Her ayrı disk için bir ölçüm; erişilemeyen yol atlanır."""
        seen: set[int] = set()
        usages = []
        for label, path in self._paths.items():
            try:
                device = os.stat(path).st_dev
                total, _, free = shutil.disk_usage(path)
            except OSError:
                continue
            if device in seen:
                continue
            seen.add(device)
            usages.append(DiskUsage(label, free, total))
        return usages
