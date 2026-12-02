"""``scheduler``, ``jobs`` ve ``run-job`` komutları; zamanlayıcı sahte."""

import io
import os
import signal
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tayers_analysis.automation.application.ports import Outcome, OutcomeKind
from tayers_analysis.automation.application.scheduler import JobStatus, RunResult, Scheduler
from tayers_analysis.automation.domain.disk import DiskUsage
from tayers_analysis.automation.domain.schedule import JobRecords, RunRecord, RunStatus
from tayers_analysis.cli.composition import Container
from tayers_analysis.cli.main import ExitCode, main
from tayers_analysis.shared.application.errors import ConfigurationError
from tayers_analysis.shared.application.verify_schema import VerifySchemaCompatibility
from tayers_analysis.shared.domain.schema import SchemaVersion
from tayers_analysis.shared.infrastructure.config.runtime_settings import RuntimeSettings
from tests.conftest import REPO_CONFIG_PATH, scoped_config

AT = datetime(2026, 10, 31, 3, 0, tzinfo=UTC)


class _Schema:
    def __init__(self, version: str) -> None:
        self._version = version

    def read_current_version(self) -> SchemaVersion:
        return SchemaVersion.parse(self._version)


class _Scheduler:
    def __init__(self, progress: Callable[[str], None], result: RunResult) -> None:
        self._progress = progress
        self._result = result
        self.calls: list[object] = []

    job_names = ("fire-update",)

    def disk_usage(self) -> list[DiskUsage]:
        return [
            DiskUsage("Docker diski", 3 * 1024**3, 40 * 1024**3),
            DiskUsage("Veri klasörünün diski", 22 * 1024**3, 229 * 1024**3),
        ]

    def status(self) -> list[JobStatus]:
        success = RunRecord(AT, AT + timedelta(minutes=4), RunStatus.SUCCEEDED, 3)
        held = RunRecord(
            AT + timedelta(days=1), AT + timedelta(days=1, minutes=3), RunStatus.HELD, 0, "Muğla"
        )
        running = RunRecord(AT + timedelta(days=2), None, RunStatus.RUNNING)
        return [
            JobStatus("fire-update", JobRecords(success, held), AT + timedelta(days=1, hours=2)),
            JobStatus("osm-update", JobRecords(success, success, running), None),
            JobStatus("tuik-update", JobRecords(success, success, running), None, abandoned=True),
        ]

    def run(self, name: str, *, approve: bool = False) -> RunResult:
        self.calls.append((name, approve))
        self._progress(f"{name}: başladı")
        return self._result

    def serve(
        self, tick_s: float, stop: Callable[[], bool], sleep: Callable[[float], None]
    ) -> None:
        self.calls.append(("serve", tick_s))
        os.kill(os.getpid(), signal.SIGTERM)  # docker stop
        assert stop()


def _run(
    tmp_path: Path,
    *argv: str,
    schema: str = "16",
    result: RunResult | None = None,
) -> tuple[int, str, list[object]]:
    calls: list[object] = []
    outcome = result or RunResult("fire-update", Outcome(OutcomeKind.UPDATED, 1))

    class _TestContainer(Container):
        def verify_schema(self) -> VerifySchemaCompatibility:
            return VerifySchemaCompatibility(_Schema(schema), self.config().expected_schema)

        def scheduler(self, progress: Callable[[str], None]) -> Scheduler:
            fake = _Scheduler(progress, outcome)
            fake.calls = calls
            return fake  # type: ignore[return-value]

    out, err = io.StringIO(), io.StringIO()
    environ = {"TAYERS_CONFIG_PATH": str(REPO_CONFIG_PATH), "TAYERS_DATA_DIR": str(tmp_path)}
    code = main(list(argv), environ=environ, out=out, err=err, container_factory=_TestContainer)
    return code, out.getvalue(), calls


def test_scheduler_runs_until_terminated_and_restores_signal_handlers(tmp_path: Path) -> None:
    before = signal.getsignal(signal.SIGTERM)

    code, out, calls = _run(tmp_path, "scheduler")

    assert code == ExitCode.OK
    assert calls == [("serve", 60)]
    assert "Zamanlayıcı başladı: fire-update (her 60 sn kontrol)" in out
    assert "Zamanlayıcı durdu." in out
    assert signal.getsignal(signal.SIGTERM) == before


def test_jobs_shows_last_runs_and_next_due(tmp_path: Path) -> None:
    code, out, _ = _run(tmp_path, "jobs")

    assert code == ExitCode.OK
    assert "Son başarılı : 2026-10-31 03:04 UTC" in out
    assert "Son çalışma  : 2026-11-01 03:03 UTC — bekletildi" in out
    assert "Gerekçe      : Muğla" in out
    assert "Sonraki vakit: 2026-11-01 05:00 UTC" in out
    assert "Şu an        : sürüyor (2026-11-02 03:00 UTC başladı)" in out
    assert out.count("Sonraki vakit") == 2  # süren işin vakti yazılmaz
    assert "yarım kaldı (2026-11-02 03:00 UTC başlamıştı" in out
    assert "Docker diski: 3,0 / 40,0 GB boş  ⚠ iş başlatılmıyor" in out
    assert "Veri klasörünün diski: 22,0 / 229,0 GB boş\n" in out


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (RunResult("fire-update", Outcome(OutcomeKind.UNCHANGED, 0)), ExitCode.OK),
        (RunResult("fire-update", Outcome(OutcomeKind.HELD, 0)), ExitCode.HELD),
        (RunResult("fire-update", error="ağ yok"), ExitCode.ERROR),
        (RunResult("fire-update"), ExitCode.ERROR),  # başka yerde çalışıyor
    ],
)
def test_run_job_exit_codes(tmp_path: Path, result: RunResult, expected: ExitCode) -> None:
    code, out, calls = _run(tmp_path, "run-job", "fire-update", "--approve", result=result)

    assert code == expected
    assert calls == [("fire-update", True)]
    assert "] fire-update: başladı" in out


def test_automation_commands_refuse_on_incompatible_schema(tmp_path: Path) -> None:
    for argv in (("scheduler",), ("jobs",), ("run-job", "fire-update")):
        code, _, calls = _run(tmp_path, *argv, schema="1")
        assert code == ExitCode.SCHEMA_INCOMPATIBLE
        assert calls == []


def test_real_container_wires_the_scheduler(tmp_path: Path) -> None:
    settings = RuntimeSettings.from_environment(
        {"TAYERS_CONFIG_PATH": str(REPO_CONFIG_PATH), "TAYERS_DATA_DIR": str(tmp_path)}
    )

    with Container(settings) as container:
        assert container.scheduler(progress=print).job_names == (
            "boundaries-update",
            "worldcover-update",
            "tuik-update",
            "osm-update",
            "fire-update",
        )


def test_unknown_job_in_config_is_rejected(tmp_path: Path) -> None:
    settings = RuntimeSettings.from_environment(
        {"TAYERS_CONFIG_PATH": str(REPO_CONFIG_PATH), "TAYERS_DATA_DIR": str(tmp_path)}
    )
    container = Container(settings)
    config = container.config()
    jobs = {**config.automation.jobs, "yol-guncelleme": config.automation.jobs["fire-update"]}
    container._config = config.model_copy(
        update={"automation": config.automation.model_copy(update={"jobs": jobs})}
    )

    with pytest.raises(ConfigurationError, match="bilinmeyen iş: yol-guncelleme"):
        container.scheduler(progress=print)


def test_study_provinces_lists_configured_provinces_without_the_database(tmp_path: Path) -> None:
    settings = RuntimeSettings.from_environment(
        {"TAYERS_CONFIG_PATH": scoped_config(tmp_path), "TAYERS_DATA_DIR": str(tmp_path)}
    )

    assert Container(settings).study_provinces() == ["Muğla"]
