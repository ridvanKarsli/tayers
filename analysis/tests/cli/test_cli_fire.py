"""``import-fires`` ve ``compute-fire`` komutları; kullanım senaryoları sahte."""

import io
from collections.abc import Callable
from datetime import date
from pathlib import Path

from tayers_analysis.cli.composition import Container
from tayers_analysis.cli.main import ExitCode, main
from tayers_analysis.fire.application.compute_fire_exposure import ComputeFireExposure
from tayers_analysis.fire.application.import_fire_history import ImportFireHistory
from tayers_analysis.fire.application.ports import FireImportSummary, FireReport, FireSummary
from tayers_analysis.fire.domain.history import HistoryWindow
from tayers_analysis.shared.application.verify_schema import VerifySchemaCompatibility
from tayers_analysis.shared.domain.schema import SchemaVersion
from tayers_analysis.shared.infrastructure.config.runtime_settings import RuntimeSettings
from tests.conftest import REPO_CONFIG_PATH, scoped_config


class _Schema:
    def __init__(self, version: str) -> None:
        self._version = version

    def read_current_version(self) -> SchemaVersion:
        return SchemaVersion.parse(self._version)


def _summary(province: str, *, data_end: date, burned: bool) -> FireSummary:
    return FireSummary(
        province=province,
        settlements=10,
        forest_contact=8,
        scored=7,
        unscored_contact=1,
        by_class={"Yüksek": 4, "Orta": 3},
        single_exit=2,
        rescored_population=7,
        history_window=HistoryWindow(date(2016, 10, 30), date(2026, 10, 30)),
        history_data_end=data_end,
        firms_products=("MODIS_SP",),
        burned_area_available=burned,
        data_version="v1",
    )


def _run(
    tmp_path: Path,
    *argv: str,
    schema: str = "16",
    data_end: date = date(2026, 1, 1),
    loaded: bool = True,
) -> tuple[int, str, list[str]]:
    calls: list[str] = []

    class _Compute:
        def __init__(self, progress: Callable[[str], None]) -> None:
            self._progress = progress

        def execute(self, province: str) -> FireReport:
            calls.append(province)
            self._progress("ölçülüyor")
            summary = _summary(province, data_end=data_end, burned=province == "Aydın")
            return FireReport(summary, [], [], {})

    class _Import:
        def __init__(self, progress: Callable[[str], None]) -> None:
            self._progress = progress

        def execute(self, *, force: bool = False) -> FireImportSummary:
            calls.append("import --force" if force else "import")
            self._progress("MODIS_SP: 2011 – 2026")
            if loaded is False and not force:
                return FireImportSummary(False, {}, {}, {}, {})
            return FireImportSummary(
                True,
                {"MODIS_SP": 1200, "MODIS_NRT": 40},
                {"MODIS_SP": ("2011", "2026"), "MODIS_NRT": ("2026-08", "2026-10")},
                {"MODIS_NRT": 3},
                {"MODIS_SP": date(2026, 7, 31)},
            )

    class _TestContainer(Container):
        def verify_schema(self) -> VerifySchemaCompatibility:
            return VerifySchemaCompatibility(_Schema(schema), self.config().expected_schema)

        def compute_fire(self, progress: Callable[[str], None]) -> ComputeFireExposure:
            return _Compute(progress)  # type: ignore[return-value]

        def import_fires(self, progress: Callable[[str], None]) -> ImportFireHistory:
            return _Import(progress)  # type: ignore[return-value]

    out, err = io.StringIO(), io.StringIO()
    environ = {"TAYERS_CONFIG_PATH": scoped_config(tmp_path), "TAYERS_DATA_DIR": str(tmp_path)}
    code = main(list(argv), environ=environ, out=out, err=err, container_factory=_TestContainer)
    return code, out.getvalue(), calls


def test_import_fires_prints_loaded_products(tmp_path: Path) -> None:
    code, out, calls = _run(tmp_path, "import-fires")

    assert code == ExitCode.OK
    assert calls == ["import"]
    assert "✓ MODIS_SP: 1200 tespit (2011 – 2026)" in out
    assert "✓ MODIS_NRT: 40 tespit (2026-08 – 2026-10)" in out
    assert "MODIS_SP 2026-07-31 gününe kadar; sonrası hızlı üründen." in out
    assert "sabit kaynak (sanayi) yakınındaki 3 tespit sayılmadı" in out
    assert "… MODIS_SP: 2011 – 2026" in out


def test_import_fires_reports_an_up_to_date_table_and_can_be_forced(tmp_path: Path) -> None:
    code, out, _ = _run(tmp_path, "import-fires", loaded=False)
    forced_code, _, forced = _run(tmp_path, "import-fires", "--force", loaded=False)

    assert code == forced_code == ExitCode.OK
    assert "yüklenecek bir şey yok" in out
    assert forced == ["import --force"]


def test_compute_fire_prints_summary_with_data_caveats(tmp_path: Path) -> None:
    code, out, calls = _run(tmp_path, "compute-fire")

    assert code == ExitCode.OK
    assert calls == ["Muğla"]
    assert "ormanla temaslı: 8 | puanlanan: 7 | temaslı ama değerlendirilemeyen: 1" in out
    assert "Düşük: 0 | Orta: 3 | Yüksek: 4 | Çok yüksek: 0" in out
    assert "son FIRMS tespiti 2025-12-31" in out
    assert "EFFIS yanmış alan verisi yok" in out
    assert "… ölçülüyor" in out


def test_compute_fire_without_caveats_for_given_provinces(tmp_path: Path) -> None:
    code, out, calls = _run(tmp_path, "compute-fire", "Aydın", data_end=date(2027, 1, 1))

    assert code == ExitCode.OK
    assert calls == ["Aydın"]
    assert "son FIRMS tespiti" not in out
    assert "EFFIS" not in out


def test_fire_commands_refuse_on_incompatible_schema(tmp_path: Path) -> None:
    for command in ("import-fires", "compute-fire"):
        code, _, calls = _run(tmp_path, command, schema="1")
        assert code == ExitCode.SCHEMA_INCOMPATIBLE
        assert calls == []


def test_real_container_wires_the_fire_use_cases(tmp_path: Path) -> None:
    settings = RuntimeSettings.from_environment(
        {"TAYERS_CONFIG_PATH": str(REPO_CONFIG_PATH), "TAYERS_DATA_DIR": str(tmp_path)}
    )

    with Container(settings) as container:
        assert isinstance(container.compute_fire(progress=print), ComputeFireExposure)
        assert isinstance(container.import_fires(progress=print), ImportFireHistory)
