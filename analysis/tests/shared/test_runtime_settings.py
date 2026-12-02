from pathlib import Path

from tayers_analysis.shared.infrastructure.config.runtime_settings import (
    DEFAULT_CONFIG_PATH,
    DEFAULT_DATA_DIR,
    DEFAULT_DB_DSN,
    DEFAULT_REPORTS_DIR,
    RuntimeSettings,
)


def test_uses_defaults_when_environment_is_empty() -> None:
    settings = RuntimeSettings.from_environment({})

    assert settings.db_dsn == DEFAULT_DB_DSN
    assert settings.config_path == DEFAULT_CONFIG_PATH
    assert settings.data_dir == DEFAULT_DATA_DIR
    assert settings.reports_dir == DEFAULT_REPORTS_DIR


def test_reads_values_from_environment() -> None:
    settings = RuntimeSettings.from_environment(
        {
            "TAYERS_DB_DSN": "postgresql://u:p@db:5432/x",
            "TAYERS_CONFIG_PATH": "/workspace/config/config.yaml",
            "TAYERS_DATA_DIR": "/workspace/data",
            "TAYERS_REPORTS_DIR": "/workspace/reports",
        }
    )

    assert settings.db_dsn == "postgresql://u:p@db:5432/x"
    assert settings.config_path == Path("/workspace/config/config.yaml")
    assert settings.data_dir == Path("/workspace/data")
    assert settings.reports_dir == Path("/workspace/reports")
