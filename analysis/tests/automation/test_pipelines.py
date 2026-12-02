"""Zamanlanmış işler (yangın, yol, sınır); kullanım senaryoları sahte."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from tayers_analysis.archive.domain.archive import ArchiveEntry, ArchiveReport
from tayers_analysis.automation.application.archive_refresh import ArchiveRefresh
from tayers_analysis.automation.application.boundaries_update import BoundariesUpdate
from tayers_analysis.automation.application.fire_update import FireUpdate, StaleDataError
from tayers_analysis.automation.application.osm_update import OsmUpdate
from tayers_analysis.automation.application.ports import OutcomeKind
from tayers_analysis.automation.application.tuik_update import StaleTuikError, TuikUpdate
from tayers_analysis.fire.application.ports import FireImportSummary, FireReport
from tayers_analysis.shared.application.errors import DownloadError, PublishHeldError
from tayers_analysis.shared.domain.errors import TayersError
from tayers_analysis.sources.application.ports import (
    LoadOutcome,
    LoadReport,
    SourceLoad,
    SourceTable,
)

NOW = datetime(2026, 10, 31, 3, 0, tzinfo=UTC)


# -- yangın güncellemesi -----------------------------------------------------------------------


def report(archived: int = 0, failures: tuple[str, ...] = ()) -> ArchiveReport:
    entry = ArchiveEntry("firms", Path("raw/firms/x.csv"), NOW, "a" * 64, "NASA")
    return ArchiveReport("firms", archived=(entry,) * archived, failures=failures)


@dataclass
class History:
    loaded: bool = True
    held: bool = False
    end: date | None = date(2026, 10, 30)
    gated: list[bool] = field(default_factory=list)

    gaps: list[str] = field(default_factory=list)

    def data_end(self) -> date | None:
        return self.end

    def coverage_gaps(self) -> list[str]:
        return self.gaps

    def execute(self, *, force: bool = False, gated: bool = False) -> FireImportSummary:
        self.gated.append(gated)
        if self.held:
            raise PublishHeldError(["MODIS_SP düştü"])
        detections = {"MODIS_SP": 10} if self.loaded else {}
        return FireImportSummary(self.loaded, detections, {}, {}, {})


@dataclass
class Fire:
    current: set[str] = field(default_factory=set)
    held: set[str] = field(default_factory=set)
    broken: set[str] = field(default_factory=set)
    computed: list[tuple[str, bool]] = field(default_factory=list)

    def is_current(self, province: str) -> bool:
        return province in self.current

    def execute(self, province: str, *, gated: bool = False) -> FireReport:
        if province in self.held:
            raise PublishHeldError(["sınıf değişimi %40"])
        if province in self.broken:
            raise TayersError("orman ızgarası yok")
        self.computed.append((province, gated))
        return FireReport(None, [], [], {})  # type: ignore[arg-type]


@dataclass
class Provinces:
    names: Sequence[str] = ("Aydın", "Muğla")

    def computed_provinces(self) -> Sequence[str]:
        return self.names


def update(
    fetched: ArchiveReport, history: History, fire: Fire, today: date = date(2026, 10, 31)
) -> FireUpdate:
    return FireUpdate(
        fetch=lambda: fetched,
        history=history,
        fire=fire,
        provinces=Provinces(),
        today=lambda: today,
        max_data_age_days=10,
    )


def test_new_data_reloads_history_and_recomputes_only_stale_provinces() -> None:
    history, fire = History(), Fire(current={"Aydın"})

    outcome = update(report(archived=2), history, fire).run(approve=False)

    assert outcome.kind is OutcomeKind.UPDATED
    assert outcome.items == 2 + 1 + 1
    assert fire.computed == [("Muğla", True)]  # kapı açık
    assert history.gated == [True]
    assert outcome.lines == (
        "FIRMS: 2 yeni dosya arşivlendi",
        "Yangın tablosu yenilendi (10 tespit)",
        "Yeniden hesaplanan: Muğla: yangın riski",
    )


def test_nothing_new_is_unchanged() -> None:
    fire = Fire(current={"Aydın", "Muğla"})

    outcome = update(report(), History(loaded=False), fire).run(approve=False)

    assert (outcome.kind, outcome.items) == (OutcomeKind.UNCHANGED, 0)


def test_interrupted_previous_run_is_completed_without_new_downloads() -> None:
    fire = Fire()  # tablo güncel, ama iller hesaplanmamış (önceki çalışma yarıda kaldı)

    outcome = update(report(), History(loaded=False), fire).run(approve=False)

    assert outcome.kind is OutcomeKind.UPDATED
    assert [p for p, _ in fire.computed] == ["Aydın", "Muğla"]


def test_held_province_keeps_others_published() -> None:
    fire = Fire(held={"Aydın"})

    outcome = update(report(), History(), fire).run(approve=False)

    assert outcome.kind is OutcomeKind.HELD
    assert fire.computed == [("Muğla", True)]
    assert "Aydın yangın riski yayımlanmadı: Kalite kapısı: sınıf değişimi %40" in outcome.lines


def test_approval_disables_the_gate() -> None:
    history, fire = History(), Fire()

    update(report(), history, fire).run(approve=True)

    assert history.gated == [False]
    assert {gated for _, gated in fire.computed} == {False}


def test_held_history_stops_before_computing() -> None:
    fire = Fire()

    outcome = update(report(), History(held=True), fire).run(approve=False)

    assert outcome.kind is OutcomeKind.HELD
    assert fire.computed == []


def test_download_failure_stops_the_run() -> None:
    history = History()

    with pytest.raises(DownloadError, match="1 dosya"):
        update(report(failures=("x.csv: 500",)), history, Fire()).run(approve=False)
    assert history.gated == []


def test_failing_province_is_reported_after_the_others() -> None:
    fire = Fire(broken={"Aydın"})

    with pytest.raises(TayersError, match="Aydın yangın riski: orman ızgarası yok"):
        update(report(), History(), fire).run(approve=False)
    assert fire.computed == [("Muğla", True)]


def test_stale_fire_data_fails_the_run_after_publishing() -> None:
    fire = Fire()

    with pytest.raises(StaleDataError, match="2026-10-01 \\(30 gün önce; sınır 10\\)"):
        update(report(), History(end=date(2026, 10, 1)), fire).run(approve=False)
    assert len(fire.computed) == 2  # sonuçlar yine de yayımlandı


def test_gap_between_standard_and_fast_products_fails_the_run() -> None:
    history = History(gaps=["MODIS_SP 2026-08-31 gününde bitiyor: 3 gün sayılamıyor"])

    with pytest.raises(StaleDataError, match="boşluk: MODIS_SP 2026-08-31"):
        update(report(), history, Fire()).run(approve=False)


def test_unknown_data_end_is_not_stale() -> None:
    outcome = update(report(), History(end=None), Fire(current={"Aydın", "Muğla"})).run(
        approve=False
    )

    assert outcome.kind is OutcomeKind.UPDATED  # tablo yenilendi


# -- yol güncellemesi ----------------------------------------------------------------------------


@dataclass
class Stage:
    name: str
    log: list[str]
    current: set[str] = field(default_factory=set)
    held: set[str] = field(default_factory=set)

    def is_current(self, province: str) -> bool:
        return province in self.current

    def execute(self, province: str, *, gated: bool = False) -> object:
        if province in self.held:
            raise PublishHeldError(["çok değişti"])
        self.log.append(f"{province}:{self.name}:{gated}")
        return None


def osm_update(
    fetched: ArchiveReport, settlements: Stage, access: Stage, pruned: int = 0
) -> OsmUpdate:
    return OsmUpdate(
        fetch=lambda: fetched,
        prune=lambda: pruned,
        settlements=settlements,
        access=access,
        provinces=lambda: ["Aydın", "Muğla"],
    )


def test_new_osm_rematches_and_recomputes_each_stale_province_in_order() -> None:
    log: list[str] = []
    settlements, access = Stage("eşleştirme", log, current={"Aydın"}), Stage("motor", log)

    outcome = osm_update(report(archived=1), settlements, access, pruned=1).run(approve=False)

    assert log == ["Aydın:motor:True", "Muğla:eşleştirme:True", "Muğla:motor:True"]
    assert outcome.kind is OutcomeKind.UPDATED
    assert outcome.items == 1 + 3
    assert "Eski OSM kopyası silindi: 1" in outcome.lines


def test_held_matching_skips_the_engine_for_that_province_only() -> None:
    log: list[str] = []
    settlements = Stage("eşleştirme", log, held={"Aydın"})

    outcome = osm_update(report(), settlements, Stage("motor", log)).run(approve=False)

    assert log == ["Muğla:eşleştirme:True", "Muğla:motor:True"]
    assert outcome.kind is OutcomeKind.HELD
    assert "Aydın eşleştirme yayımlanmadı: Kalite kapısı: çok değişti" in outcome.lines


def test_up_to_date_provinces_mean_no_change() -> None:
    log: list[str] = []
    both = {"Aydın", "Muğla"}

    outcome = osm_update(
        report(), Stage("eşleştirme", log, current=both), Stage("motor", log, current=both)
    ).run(approve=True)

    assert (outcome.kind, log) == (OutcomeKind.UNCHANGED, [])


def test_failed_osm_download_stops_before_any_province() -> None:
    log: list[str] = []

    with pytest.raises(DownloadError, match="OSM indirilemedi"):
        osm_update(report(failures=("pbf: 503",)), Stage("e", log), Stage("m", log)).run(
            approve=False
        )
    assert log == []


# -- sınır güncellemesi --------------------------------------------------------------------------


def loads(*outcomes: LoadOutcome, unmatched: tuple[tuple[str, str], ...] = ()) -> LoadReport:
    return LoadReport(
        tuple(SourceLoad(SourceTable.BOUNDARIES, o, 1054, 2) for o in outcomes), unmatched
    )


def test_new_boundaries_are_loaded() -> None:
    outcome = BoundariesUpdate(
        fetch=lambda: report(archived=2), load=lambda: loads(LoadOutcome.LOADED)
    ).run(approve=False)

    assert outcome.kind is OutcomeKind.UPDATED
    assert "boundaries: 1054 satır yüklendi" in outcome.lines


def test_unchanged_boundaries() -> None:
    outcome = BoundariesUpdate(fetch=report, load=lambda: loads(LoadOutcome.CURRENT)).run(
        approve=False
    )

    assert (outcome.kind, outcome.items) == (OutcomeKind.UNCHANGED, 0)


def test_boundary_names_that_no_longer_match_fail_the_run() -> None:
    update_ = BoundariesUpdate(
        fetch=lambda: report(archived=1),
        load=lambda: loads(LoadOutcome.LOADED, unmatched=(("Muğla", "Yeni İlçe"),)),
    )

    with pytest.raises(TayersError, match="Yeni İlçe"):
        update_.run(approve=False)

    with pytest.raises(DownloadError, match="Sınırlar indirilemedi"):
        BoundariesUpdate(fetch=lambda: report(failures=("x",)), load=loads).run(approve=False)


# -- TÜİK ---------------------------------------------------------------------------------------


@dataclass
class Inbox:
    files: list[Path] = field(default_factory=list)
    processed: list[str] = field(default_factory=list)
    archived: list[str] = field(default_factory=list)


def tuik(inbox: Inbox, latest: int | None = 2025, today: date = date(2026, 10, 31)) -> TuikUpdate:
    def archive(file: Path) -> ArchiveReport:
        inbox.archived.append(file.name)
        return report(archived=1)

    return TuikUpdate(
        inbox=lambda: inbox.files,
        archive=archive,
        processed=lambda file: inbox.processed.append(file.name),
        load=lambda: LoadReport((SourceLoad(SourceTable.TUIK, LoadOutcome.LOADED, 50437, 2),), ()),
        latest_year=lambda: latest,
        today=lambda: today,
        release_day=(2, 15),
        instructions="biruni.tuik.gov.tr/medas",
    )


def test_dropped_tuik_files_are_archived_loaded_and_moved_aside() -> None:
    inbox = Inbox([Path("/in/koy.xls"), Path("/in/mahalle.xls")])

    outcome = tuik(inbox).run(approve=False)

    assert inbox.archived == inbox.processed == ["koy.xls", "mahalle.xls"]
    assert outcome.kind is OutcomeKind.UPDATED
    assert "tuik: 50437 satır yüklendi" in outcome.lines


def test_empty_inbox_with_current_year_is_unchanged() -> None:
    outcome = tuik(Inbox()).run(approve=False)

    assert (outcome.kind, outcome.lines) == (
        OutcomeKind.UNCHANGED,
        ("Gelen kutusu boş; TÜİK verisi güncel",),
    )


@pytest.mark.parametrize(
    ("today", "latest", "stale"),
    [
        (date(2027, 2, 14), 2025, False),  # 2026 sonuçları henüz yayımlanmadı
        (date(2027, 2, 15), 2025, True),
        (date(2027, 2, 15), 2026, False),
        (date(2026, 10, 31), None, True),
    ],
)
def test_reminds_when_the_new_year_is_published_but_missing(
    today: date, latest: int | None, stale: bool
) -> None:
    run = tuik(Inbox(), latest=latest, today=today)

    if stale:
        with pytest.raises(StaleTuikError, match="analysis/data/inbox/"):
            run.run(approve=False)
    else:
        run.run(approve=False)


def test_archive_refresh_reports_new_files_and_failures() -> None:
    assert ArchiveRefresh("Orman haritası", fetch=lambda: report(archived=3)).run(
        approve=False
    ).lines == ("Orman haritası: 3 yeni dosya arşivlendi",)
    assert (
        ArchiveRefresh("Orman haritası", fetch=report).run(approve=False).kind
        is OutcomeKind.UNCHANGED
    )
    with pytest.raises(DownloadError, match="Orman haritası indirilemedi"):
        ArchiveRefresh("Orman haritası", fetch=lambda: report(failures=("t.tif: 500",))).run(
            approve=False
        )


@dataclass
class Tiles:
    current: bool
    runs: int = 0

    def is_current(self) -> bool:
        return self.current

    def execute(self, *, force: bool = False) -> object:
        self.runs += 1
        return None


def test_map_refresh_regenerates_stale_tiles_after_downloading() -> None:
    stale, fresh = Tiles(current=False), Tiles(current=True)

    outcome = ArchiveRefresh("Harita", fetch=report, tiles=stale).run(approve=False)
    unchanged = ArchiveRefresh("Harita", fetch=report, tiles=fresh).run(approve=False)

    assert stale.runs == 1
    assert outcome.kind is OutcomeKind.UPDATED
    assert outcome.lines[-1] == "Harita karoları yeniden üretildi"
    assert fresh.runs == 0
    assert unchanged.kind is OutcomeKind.UNCHANGED


def test_provinces_without_household_size_are_listed_as_skipped() -> None:
    log: list[str] = []
    both = {"Aydın", "Muğla"}
    update_ = OsmUpdate(
        fetch=report,
        prune=lambda: 0,
        settlements=Stage("e", log, current=both),
        access=Stage("m", log, current=both),
        provinces=lambda: ["Aydın", "Muğla"],
        skipped=lambda: [f"İl{i}" for i in range(7)],
    )

    outcome = update_.run(approve=False)

    assert outcome.lines[-1] == (
        "Hane büyüklüğü tanımsız olduğu için atlanan il: 7 (İl0, İl1, İl2, İl3, İl4 ve 2 il "
        "daha); config.yaml → households"
    )
