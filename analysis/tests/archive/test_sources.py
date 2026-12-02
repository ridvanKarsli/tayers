"""Veri kaynaklarının (Strategy) testleri: hangi dosyayı hangi adresten planladıkları ve
özel indirme kuralları (MD5 doğrulama, GLO-90'a düşme, FIRMS birleştirme)."""

import hashlib
from collections.abc import Callable
from pathlib import Path

import pytest

from tayers_analysis.archive.domain.archive import PlannedFile
from tayers_analysis.archive.infrastructure.sources.base import tile_label
from tayers_analysis.archive.infrastructure.sources.copernicus_dem import CopernicusDemSource
from tayers_analysis.archive.infrastructure.sources.corine import CorineSource
from tayers_analysis.archive.infrastructure.sources.firms import FirmsSource
from tayers_analysis.archive.infrastructure.sources.geoboundaries import GeoBoundariesSource
from tayers_analysis.archive.infrastructure.sources.geofabrik import (
    GeofabrikOsmSource,
    find_pbf_url,
)
from tayers_analysis.archive.infrastructure.sources.worldcover import WorldCoverSource
from tayers_analysis.shared.application.config import (
    BoundingBoxConfig,
    CopernicusDemConfig,
    CorineConfig,
    FirmsConfig,
    GeoBoundariesConfig,
    OsmSourceConfig,
    WorldCoverConfig,
)
from tayers_analysis.shared.application.errors import (
    ConfigurationError,
    DownloadError,
    IntegrityError,
    RateLimitedError,
    UnexpectedResponseError,
)
from tayers_analysis.shared.domain.geo import BoundingBox
from tests.fakes import FakeRemote

MUGLA = BoundingBox(26.9, 36.1, 29.95, 37.9)


@pytest.mark.parametrize(
    ("lat", "lon", "suffix", "label"),
    [(36, 27, "", "N36E027"), (-3, -45, "", "S03W045"), (36, 27, "_00", "N36_00_E027_00")],
)
def test_tile_label(lat: int, lon: int, suffix: str, label: str) -> None:
    assert tile_label(lat, lon, lat_digits=2, lon_digits=3, suffix=suffix) == label


class TestGeofabrik:
    INDEX = "https://geofabrik.test/index-v1.json"
    PBF = "https://geofabrik.test/europe/turkey-latest.osm.pbf"
    CATALOG = {
        "features": [
            {"properties": {"id": "greece", "urls": {"pbf": "https://geofabrik.test/greece.pbf"}}},
            {"properties": {"id": "turkey", "urls": {"pbf": PBF}}},
        ]
    }

    def _source(self, remote: FakeRemote) -> GeofabrikOsmSource:
        config = OsmSourceConfig(index_url=self.INDEX, region_id="turkey")
        return GeofabrikOsmSource(config, reader=remote, downloader=remote)

    def test_resolves_download_address_from_official_catalog(self) -> None:
        remote = FakeRemote(json={self.INDEX: self.CATALOG})

        assert self._source(remote).plan() == [
            PlannedFile(file_name="turkey-latest.osm.pbf", locator=self.PBF)
        ]

    @pytest.mark.parametrize(
        ("catalog", "message"),
        [
            ({}, "features"),
            ({"features": [{"properties": {"id": "greece"}}]}, "bulunamadı"),
            ({"features": [{"properties": {"id": "turkey", "urls": {}}}]}, "pbf adresi yok"),
        ],
    )
    def test_reports_unexpected_catalogs(self, catalog: object, message: str) -> None:
        with pytest.raises(DownloadError, match=message):
            find_pbf_url(catalog, "turkey")

    def test_verifies_download_against_published_md5(self, tmp_path: Path) -> None:
        content = b"osm verisi"
        md5 = hashlib.md5(content, usedforsecurity=False).hexdigest()
        remote = FakeRemote(
            files={self.PBF: content}, text={f"{self.PBF}.md5": f"{md5}  turkey-latest.osm.pbf\n"}
        )
        target = tmp_path / "turkey-latest.osm.pbf"

        self._source(remote).fetch(PlannedFile("turkey-latest.osm.pbf", locator=self.PBF), target)

        assert target.read_bytes() == content

    def test_deletes_corrupt_download(self, tmp_path: Path) -> None:
        remote = FakeRemote(files={self.PBF: b"bozuk"}, text={f"{self.PBF}.md5": "0" * 32})
        target = tmp_path / "turkey-latest.osm.pbf"

        with pytest.raises(IntegrityError, match="bozuk indi"):
            self._source(remote).fetch(
                PlannedFile("turkey-latest.osm.pbf", locator=self.PBF), target
            )
        assert not target.exists()


class TestGeoBoundaries:
    API = "https://gb.test/api/current/gbOpen"

    def _source(self, remote: FakeRemote) -> GeoBoundariesSource:
        config = GeoBoundariesConfig(api_url=self.API, iso3="TUR", levels=["ADM1", "ADM2"])
        return GeoBoundariesSource(config, reader=remote, downloader=remote)

    def test_plans_one_geojson_per_level_from_api_metadata(self) -> None:
        remote = FakeRemote(
            json={
                f"{self.API}/TUR/ADM1/": {"gjDownloadURL": "https://gb.test/adm1.geojson"},
                f"{self.API}/TUR/ADM2/": [{"gjDownloadURL": "https://gb.test/adm2.geojson"}],
            }
        )

        assert self._source(remote).plan() == [
            PlannedFile("geoBoundaries-TUR-ADM1.geojson", locator="https://gb.test/adm1.geojson"),
            PlannedFile("geoBoundaries-TUR-ADM2.geojson", locator="https://gb.test/adm2.geojson"),
        ]

    def test_reports_missing_download_address(self) -> None:
        remote = FakeRemote(json={f"{self.API}/TUR/ADM1/": {"boundaryName": "Türkiye"}})

        with pytest.raises(DownloadError, match="ADM1"):
            self._source(remote).plan()


def test_worldcover_plans_tiles_covering_study_area() -> None:
    config = WorldCoverConfig(
        base_url="https://wc.test/v200/2021/map",
        tile_degrees=3,
        file_template="ESA_WorldCover_10m_2021_v200_{tile}_Map.tif",
    )

    planned = WorldCoverSource(config, area=MUGLA, downloader=FakeRemote()).plan()

    assert [p.locator for p in planned] == [
        "https://wc.test/v200/2021/map/ESA_WorldCover_10m_2021_v200_N36E024_Map.tif",
        "https://wc.test/v200/2021/map/ESA_WorldCover_10m_2021_v200_N36E027_Map.tif",
    ]
    assert all(p.optional and p.immutable for p in planned)


def test_corine_plans_one_degree_tiles_on_the_forest_grid() -> None:
    config = CorineConfig(
        image_service_url="https://clc.test/ImageServer/",
        tile_degrees=1,
        pixels_per_degree=1000,
        bbox=BoundingBoxConfig(min_lon=27.5, min_lat=36.5, max_lon=29.0, max_lat=37.2),
    )

    planned = CorineSource(config, downloader=FakeRemote()).plan()

    assert [p.file_name for p in planned] == [
        "CLC2018_N36E027.tif",
        "CLC2018_N36E028.tif",
        "CLC2018_N37E027.tif",
        "CLC2018_N37E028.tif",
    ]
    first = planned[0].locator
    assert first.startswith("https://clc.test/ImageServer/exportImage?bbox=27%2C36%2C28%2C37")
    assert "size=1000%2C1000" in first
    assert "interpolation=RSP_NearestNeighbor" in first
    assert all(p.immutable and not p.optional for p in planned)


class TestCopernicusDem:
    CONFIG = CopernicusDemConfig(
        glo30_base_url="https://dem30.test", glo90_base_url="https://dem90.test"
    )
    AREA = BoundingBox(27.2, 36.2, 28.8, 36.8)  # İki karo: N36E027, N36E028

    @staticmethod
    def _url(base: str, code: str, tile: str) -> str:
        name = f"Copernicus_DSM_COG_{code}_{tile}_DEM"
        return f"{base}/{name}/{name}.tif"

    def test_prefers_glo30_and_falls_back_to_glo90(self) -> None:
        glo30_e027 = self._url("https://dem30.test", "10", "N36_00_E027_00")
        glo90_e028 = self._url("https://dem90.test", "30", "N36_00_E028_00")
        remote = FakeRemote(existing={glo30_e027, glo90_e028})

        planned = CopernicusDemSource(
            self.CONFIG, self.AREA, probe=remote, downloader=remote
        ).plan()

        assert [p.locator for p in planned] == [glo30_e027, glo90_e028]
        assert all(p.immutable for p in planned)
        assert planned[1].file_name == "Copernicus_DSM_COG_30_N36_00_E028_00_DEM.tif"

    def test_tile_missing_in_both_is_planned_as_optional_glo30(self) -> None:
        remote = FakeRemote()

        planned = CopernicusDemSource(
            self.CONFIG, self.AREA, probe=remote, downloader=remote
        ).plan()

        assert all(p.optional and "COG_10" in p.file_name for p in planned)

    def test_can_prefer_glo90_for_the_relief_layer(self) -> None:
        glo30_e027 = self._url("https://dem30.test", "10", "N36_00_E027_00")
        glo90_e027 = self._url("https://dem90.test", "30", "N36_00_E027_00")
        remote = FakeRemote(existing={glo30_e027, glo90_e027})
        config = self.CONFIG.model_copy(update={"prefer_glo90": True})

        planned = CopernicusDemSource(config, self.AREA, probe=remote, downloader=remote).plan()

        assert planned[0].locator == glo90_e027
        assert "COG_30" in planned[1].file_name  # ikisi de yok: tercih edilen


class TestFirms:
    API = "https://firms.test/api/area/csv"
    AVAILABILITY_API = "https://firms.test/api/data_availability/csv"
    KEY = "0123456789abcdef0123456789abcdef"
    HEADER = "latitude,longitude,brightness,acq_date"
    AVAILABILITY_URL = f"{AVAILABILITY_API}/{KEY}/ALL"
    # SP 2021 tamam, 2022 ilk çeyreği var; NRT Mart'tan Mayıs ortasına.
    AVAILABILITY = (
        "data_id,min_date,max_date\n"
        "MODIS_NRT,2022-03-01,2022-05-10\n"
        "MODIS_SP,2000-11-01,2022-03-31\n"
        "VIIRS_SNPP_SP,2012-01-20,2021-12-31\n"
    )

    def _config(self, **overrides: object) -> FirmsConfig:
        values: dict[str, object] = {
            "api_url": self.API,
            "availability_url": self.AVAILABILITY_API,
            "area": {
                "label": "MUG",
                "bbox": {"min_lon": 26.9, "min_lat": 36.1, "max_lon": 29.95, "max_lat": 37.9},
            },
            "products": [{"id": "MODIS_SP", "first_year": 2021}],
            "day_range": 5,
            "request_pause_s": 0.0,
            "rate_limit_wait_s": 600,
            "rate_limit_retries": 2,
        }
        values.update(overrides)
        return FirmsConfig.model_validate(values)

    def _reader(self, chunk: Callable[[str], str] | None = None) -> FakeRemote:
        outer = self

        class Reader(FakeRemote):
            def get_text(self, url: str) -> str:
                self.requested.append(url)
                if url == outer.AVAILABILITY_URL:
                    return outer.AVAILABILITY
                return chunk(url) if chunk else f"{outer.HEADER}\n"

        return Reader()

    def _planned(self, source: FirmsSource, file_name: str) -> PlannedFile:
        return next(p for p in source.plan() if p.file_name == file_name)

    def test_plans_periods_from_firms_availability(self) -> None:
        products = [
            {"id": "MODIS_SP", "first_year": 2020, "near_real_time": "MODIS_NRT"},
            {"id": "VIIRS_SNPP_SP", "first_year": 2021},
        ]
        source = FirmsSource(self._config(products=products), self._reader(), self.KEY)

        planned = source.plan()

        assert [(p.file_name, p.immutable) for p in planned] == [
            ("FIRMS_AVAILABILITY.csv", False),
            ("MODIS_SP_MUG_2020.csv", True),
            ("MODIS_SP_MUG_2021.csv", True),
            ("MODIS_SP_MUG_2022_partial.csv", False),  # SP 2022'yi henüz tamamlamadı.
            ("MODIS_NRT_MUG_2022-04.csv", True),  # SP Mart sonunda bitiyor: NRT Nisan'dan.
            ("MODIS_NRT_MUG_2022-05_partial.csv", False),
            ("VIIRS_SNPP_SP_MUG_2021.csv", True),
        ]

    def test_requires_map_key_with_instructions(self) -> None:
        source = FirmsSource(self._config(), reader=FakeRemote(), map_key=None)

        with pytest.raises(ConfigurationError, match="TAYERS_FIRMS_MAP_KEY"):
            source.plan()

    def test_unexpected_availability_answer_is_a_download_error(self) -> None:
        reader = FakeRemote(text={self.AVAILABILITY_URL: "Invalid MAP_KEY."})

        with pytest.raises(DownloadError, match="veri kapsamı"):
            FirmsSource(self._config(), reader, self.KEY).plan()

    def test_archives_the_availability_answer_itself(self, tmp_path: Path) -> None:
        source = FirmsSource(self._config(), self._reader(), self.KEY, lambda _: None)
        target = tmp_path / "FIRMS_AVAILABILITY.csv"

        source.fetch(self._planned(source, "FIRMS_AVAILABILITY.csv"), target)

        assert target.read_text(encoding="utf-8") == self.AVAILABILITY

    def test_merges_all_chunks_with_a_single_header(self, tmp_path: Path) -> None:
        first = f"{self.API}/{self.KEY}/MODIS_SP/26.9,36.1,29.95,37.9/5/2021-01-01"

        def chunk(url: str) -> str:
            return f"{self.HEADER}\n36.5,28.1,320,2021-01-02\n" if url == first else self.HEADER

        reader = self._reader(chunk)
        pauses: list[float] = []
        source = FirmsSource(self._config(request_pause_s=0.3), reader, self.KEY, pauses.append)
        planned = self._planned(source, "MODIS_SP_MUG_2021.csv")
        reader.requested.clear()
        target = tmp_path / "MODIS_SP_MUG_2021.csv"

        source.fetch(planned, target)

        assert target.read_text(encoding="utf-8").splitlines() == [
            self.HEADER,
            "36.5,28.1,320,2021-01-02",
        ]
        assert len(reader.requested) == 73
        assert reader.requested[0] == first
        assert reader.requested[-1].endswith("/5/2021-12-27")
        assert pauses == [0.3] * 73

    def test_partial_period_stops_at_the_last_available_day(self, tmp_path: Path) -> None:
        reader = self._reader()
        source = FirmsSource(self._config(), reader, self.KEY, lambda _: None)
        planned = self._planned(source, "MODIS_SP_MUG_2022_partial.csv")
        reader.requested.clear()

        source.fetch(planned, tmp_path / "x.csv")

        assert len(reader.requested) == 18  # 1 Ocak – 31 Mart: 90 gün.
        assert reader.requested[-1].endswith("/5/2022-03-27")

    def test_non_csv_answer_stops_without_producing_the_final_file(self, tmp_path: Path) -> None:
        source = FirmsSource(
            self._config(), self._reader(lambda _: "Invalid MAP_KEY."), self.KEY, lambda _: None
        )
        target = tmp_path / "MODIS_SP_MUG_2021.csv"

        with pytest.raises(DownloadError, match="Invalid MAP_KEY"):
            source.fetch(self._planned(source, "MODIS_SP_MUG_2021.csv"), target)
        assert not target.exists()  # Yarım iş .part'ta kalır; anahtar düzeltilince sürer.

    def test_resumes_from_last_completed_chunk_after_interruption(self, tmp_path: Path) -> None:
        calls: list[str] = []

        def flaky(url: str) -> str:
            calls.append(url)
            if len(calls) == 3:
                raise DownloadError("bağlantı koptu")
            return f"{TestFirms.HEADER}\n36.5,28.1,320,{url.rsplit('/', 1)[-1]}\n"

        source = FirmsSource(self._config(), self._reader(flaky), self.KEY, lambda _: None)
        target = tmp_path / "MODIS_SP_MUG_2021.csv"
        planned = self._planned(source, "MODIS_SP_MUG_2021.csv")
        with pytest.raises(DownloadError):
            source.fetch(planned, target)

        source.fetch(planned, target)

        lines = target.read_text(encoding="utf-8").splitlines()
        assert lines[0] == self.HEADER
        assert len(lines) == 1 + 73  # Başlık bir kez, her parça bir satır, tekrar yok.
        assert len(calls) == 74  # 2 başarılı + 1 hatalı + kalan 71 parça.
        assert calls[3].endswith("/2021-01-11")  # Kesilen parçadan devam etti.
        assert not (tmp_path / "MODIS_SP_MUG_2021.csv.progress").exists()

    @pytest.mark.parametrize(
        "limit",
        [
            "Exceeding allowed transaction limit.",
            RateLimitedError("429"),
            UnexpectedResponseError("400", 400, "Exceeding allowed transaction limit."),
        ],
        ids=["metin", "http-429", "http-400-aciklamali"],
    )
    def test_waits_out_the_rate_limit_and_retries(
        self, tmp_path: Path, limit: str | Exception
    ) -> None:
        answers: list[str | Exception] = [limit]

        def limited(_: str) -> str:
            answer = answers.pop() if answers else f"{TestFirms.HEADER}\n"
            if isinstance(answer, Exception):
                raise answer
            return answer

        waits: list[float] = []
        source = FirmsSource(self._config(), self._reader(limited), self.KEY, waits.append)

        source.fetch(self._planned(source, "MODIS_SP_MUG_2021.csv"), tmp_path / "x.csv")

        assert waits[0] == 600

    def test_rate_limit_wait_is_reported(self, tmp_path: Path) -> None:
        answers = ["Exceeding allowed transaction limit."]
        messages: list[str] = []

        def limited(_: str) -> str:
            return answers.pop() if answers else f"{TestFirms.HEADER}\n"

        source = FirmsSource(
            self._config(), self._reader(limited), self.KEY, lambda _: None, messages.append
        )
        source.fetch(self._planned(source, "MODIS_SP_MUG_2021.csv"), tmp_path / "x.csv")

        assert messages == ["FIRMS istek sınırı doldu; 10 dakika bekleniyor"]

    def test_waits_out_the_rate_limit_on_the_availability_request(self) -> None:
        answers = iter(["Exceeding allowed transaction limit.", self.AVAILABILITY])

        class Limited(FakeRemote):
            def get_text(self, url: str) -> str:
                return next(answers)

        waits: list[float] = []

        planned = FirmsSource(self._config(), Limited(), self.KEY, waits.append).plan()

        assert waits == [600]
        assert planned[0].file_name == "FIRMS_AVAILABILITY.csv"

    def test_other_http_400_is_not_mistaken_for_a_limit(self, tmp_path: Path) -> None:
        def bad_request(_: str) -> str:
            raise UnexpectedResponseError("400", 400, "Invalid area coordinates.")

        waits: list[float] = []
        source = FirmsSource(self._config(), self._reader(bad_request), self.KEY, waits.append)

        with pytest.raises(UnexpectedResponseError, match="400"):
            source.fetch(self._planned(source, "MODIS_SP_MUG_2021.csv"), tmp_path / "x.csv")
        assert waits == []

    def test_gives_up_when_rate_limit_persists(self, tmp_path: Path) -> None:
        waits: list[float] = []
        source = FirmsSource(
            self._config(),
            self._reader(lambda _: "Exceeding allowed transaction limit."),
            self.KEY,
            waits.append,
        )

        with pytest.raises(DownloadError, match="sınırı"):
            source.fetch(self._planned(source, "MODIS_SP_MUG_2021.csv"), tmp_path / "x.csv")
        assert waits == [600, 600]

    def test_rejects_duplicate_products_and_too_long_day_range(self) -> None:
        with pytest.raises(ValueError, match="tekrarlanamaz"):
            self._config(
                products=[
                    {"id": "MODIS_SP", "first_year": 2021, "near_real_time": "MODIS_NRT"},
                    {"id": "VIIRS_SNPP_SP", "first_year": 2021, "near_real_time": "MODIS_NRT"},
                ]
            )
        with pytest.raises(ValueError, match="day_range"):
            self._config(day_range=6)
        with pytest.raises(ValueError, match="_NRT"):
            self._config(products=[{"id": "MODIS_SP", "first_year": 2021, "near_real_time": "X"}])
