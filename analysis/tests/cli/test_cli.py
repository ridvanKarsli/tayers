import io
from pathlib import Path

import pytest

from tayers_analysis.cli.composition import Container
from tayers_analysis.cli.main import ExitCode, main
from tayers_analysis.shared.application.errors import DataStoreUnavailableError
from tayers_analysis.shared.application.verify_schema import VerifySchemaCompatibility
from tayers_analysis.shared.domain.schema import SchemaVersion
from tayers_analysis.shared.infrastructure.config.runtime_settings import RuntimeSettings
from tests.conftest import REPO_CONFIG_PATH

REPO_ENV = {"TAYERS_CONFIG_PATH": str(REPO_CONFIG_PATH)}


class _StaticReader:
    def __init__(self, version: str) -> None:
        self._version = version

    def read_current_version(self) -> SchemaVersion:
        return SchemaVersion.parse(self._version)


class _UnreachableReader:
    def read_current_version(self) -> SchemaVersion:
        raise DataStoreUnavailableError("bağlantı reddedildi")


def _container_with_reader(reader: object) -> type[Container]:
    """Gerçek veritabanı yerine verilen okuyucuyu kullanan bir Container türetir."""

    class _TestContainer(Container):
        def verify_schema(self) -> VerifySchemaCompatibility:
            return VerifySchemaCompatibility(
                reader=reader,  # type: ignore[arg-type]
                expected=self.config().expected_schema,
            )

    return _TestContainer


def _run(
    *argv: str,
    environ: dict[str, str] | None = None,
    container: type[Container] = Container,
) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = main(
        list(argv),
        environ=REPO_ENV if environ is None else environ,
        out=out,
        err=err,
        container_factory=container,
    )
    return code, out.getvalue(), err.getvalue()


def test_validate_config_succeeds_for_repository_config() -> None:
    code, out, _ = _run("validate-config")

    assert code == ExitCode.OK
    assert "Ayar dosyası geçerli" in out


def test_validate_config_reports_missing_file(tmp_path: Path) -> None:
    code, _, err = _run("validate-config", environ={"TAYERS_CONFIG_PATH": str(tmp_path / "x.yaml")})

    assert code == ExitCode.ERROR
    assert err.startswith("HATA: Ayar dosyası bulunamadı")


def test_check_schema_succeeds_when_versions_match() -> None:
    code, out, _ = _run("check-schema", container=_container_with_reader(_StaticReader("16")))

    assert code == ExitCode.OK
    assert "Şema uyumlu" in out


def test_check_schema_fails_and_advises_when_database_is_behind() -> None:
    code, out, _ = _run("check-schema", container=_container_with_reader(_StaticReader("0.9")))

    assert code == ExitCode.SCHEMA_INCOMPATIBLE
    assert "Backend'i yeniden başlatın" in out


def test_check_schema_fails_and_advises_when_database_is_ahead() -> None:
    code, out, _ = _run("check-schema", container=_container_with_reader(_StaticReader("17")))

    assert code == ExitCode.SCHEMA_INCOMPATIBLE
    assert "Analiz motorunu" in out


def test_check_schema_reports_unreachable_database() -> None:
    code, _, err = _run("check-schema", container=_container_with_reader(_UnreachableReader()))

    assert code == ExitCode.ERROR
    assert "bağlantı reddedildi" in err


class _BuggyReader:
    def read_current_version(self) -> SchemaVersion:
        raise ZeroDivisionError("yazılım hatası")


def test_unexpected_error_has_its_own_exit_code_and_keeps_traceback() -> None:
    code, _, err = _run("check-schema", container=_container_with_reader(_BuggyReader()))

    assert code == ExitCode.UNEXPECTED_ERROR
    assert "BEKLENMEYEN HATA" in err
    assert "ZeroDivisionError" in err


def test_exit_codes_are_distinct_from_argparse_usage_error() -> None:
    assert len({int(code) for code in ExitCode} | {2}) == len(ExitCode) + 1


def test_unknown_command_exits_with_usage_error() -> None:
    with pytest.raises(SystemExit) as exit_info:
        _run("bilinmeyen")

    assert exit_info.value.code == 2


def test_container_reads_config_only_once() -> None:
    container = Container(RuntimeSettings.from_environment(REPO_ENV))

    assert container.config() is container.config()
