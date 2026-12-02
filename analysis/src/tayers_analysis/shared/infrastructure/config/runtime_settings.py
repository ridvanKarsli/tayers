"""Çalışma ortamı ayarları (ortam değişkenlerinden).

Analiz ayarları (eşikler, katsayılar) ``config.yaml`` dosyasındadır ve depoya
girer. Ortama özgü değerler (veritabanı adresi, klasörler) ise ortam
değişkenlerinden okunur ve depoya girmez.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

# docker-compose.db-port.yml ile açılan porta bağlanır; yalnızca yerel geliştirme içindir.
DEFAULT_DB_DSN = "postgresql://tayers:tayers_dev_only@localhost:55432/tayers"


DEFAULT_CONFIG_PATH = Path("config/config.yaml")


DEFAULT_DATA_DIR = Path("data")


DEFAULT_REPORTS_DIR = Path("reports")


@dataclass(frozen=True, slots=True)
class RuntimeSettings:
    """Analiz motorunun çalıştığı ortama ait değerler."""

    db_dsn: str
    config_path: Path
    data_dir: Path
    reports_dir: Path = DEFAULT_REPORTS_DIR
    firms_map_key: str | None = None

    @classmethod
    def from_environment(cls, environ: Mapping[str, str]) -> RuntimeSettings:
        """Ortam değişkenlerinden ayar üretir; eksik olanlar için varsayılan kullanır.

        Ortam sözlüğü parametre olarak alınır (``os.environ`` doğrudan okunmaz);
        böylece testler gerçek ortamı değiştirmeden çalışır.
        """
        return cls(
            db_dsn=environ.get("TAYERS_DB_DSN", DEFAULT_DB_DSN),
            config_path=Path(environ.get("TAYERS_CONFIG_PATH", str(DEFAULT_CONFIG_PATH))),
            data_dir=Path(environ.get("TAYERS_DATA_DIR", str(DEFAULT_DATA_DIR))),
            reports_dir=Path(environ.get("TAYERS_REPORTS_DIR", str(DEFAULT_REPORTS_DIR))),
            firms_map_key=environ.get("TAYERS_FIRMS_MAP_KEY", "").strip() or None,
        )
