"""config.yaml şemasının ve okuyucusunun testleri.

Her hatalı ayar testi, depodaki gerçek dosyadan başlayıp TEK bir kuralı bozar;
böylece testin neden başarısız olduğu açıkça bellidir.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from tayers_analysis.settlements.application.match_settlements import matching_rules
from tayers_analysis.shared.application.config import StudyArea
from tayers_analysis.shared.application.errors import ConfigurationError
from tayers_analysis.shared.infrastructure.config.yaml_config_loader import load_analysis_config
from tests.conftest import REPO_CONFIG_PATH

WriteConfig = Callable[[dict[str, Any]], Path]


def test_repository_config_is_valid() -> None:
    config = load_analysis_config(REPO_CONFIG_PATH)

    assert config.config_version
    assert str(config.expected_schema) == "16"
    assert config.study_area.provinces
    assert config.road_graph.capacity_by_class["primary"].capacity_vph > 0


def test_cova_table_matches_specification() -> None:
    rules = load_analysis_config(REPO_CONFIG_PATH).cova_min_exits

    assert [(rule.min_households, rule.min_exits) for rule in rules] == [
        (1, 1),
        (51, 2),
        (301, 3),
        (601, 4),
    ]


def test_missing_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="bulunamadı"):
        load_analysis_config(tmp_path / "yok.yaml")


def test_invalid_yaml_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "bozuk.yaml"
    path.write_text("config_version: [kapanmayan", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="geçerli YAML değil"):
        load_analysis_config(path)


def _break(config: dict[str, Any], dotted_path: str, value: Any) -> dict[str, Any]:
    """Noktalı yoldaki değeri değiştirir: 'risk_score.weights.non_forest_exits'."""
    *parents, leaf = dotted_path.split(".")
    node: Any = config
    for key in parents:
        node = node[int(key)] if isinstance(node, list) else node[key]
    if isinstance(node, list):
        node[int(leaf)] = value
    else:
        node[leaf] = value
    return config


@pytest.mark.parametrize(
    ("dotted_path", "value", "expected_location"),
    [
        ("risk_score.points.exit_forest_max", 30, "risk_score.points"),
        ("risk_score.points.exit_count", {0: 40, 1: 55}, "azalmalı"),
        ("risk_score.classes.1.min", 30, "risk_score"),
        ("risk_score.classes.3.max", 90, "risk_score"),
        ("cova_min_exits.2.min_households", 400, "cova_min_exits"),
        ("cova_min_exits.3.max_households", 9999, "cova_min_exits"),
        ("cova_min_exits.1.max_households", 10, "cova_min_exits.1"),
        ("safe_zone.relaxed_max_forest_ratio", 0.05, "safe_zone"),
        ("safe_zone.max_forest_ratio", 1.5, "safe_zone.max_forest_ratio"),
        ("road_graph.capacity_by_class.primary.capacity_vph", 0, "road_graph"),
        ("expected_schema_version", "v1", "expected_schema_version"),
        ("study_area.provinces", [], "study_area.provinces"),
        ("settlement_matching.rural_place_types", ["village", "town"], "rural_place_types"),
        ("settlement_matching.hamlet_place_types", ["farm"], "hamlet_place_types"),
        (
            "settlement_matching.place_types",
            ["village", "village", "hamlet", "isolated_dwelling"],
            "tekrar",
        ),
        ("settlement_matching.footprint_min_buildings", 2, "footprint_min_buildings"),
        (
            "settlement_matching.location_overrides",
            [
                {
                    "tuik_code": "1",
                    "tuik_kind": "mahalle",
                    "lat": 37.0,
                    "lon": 28.0,
                    "reason": "kısa",
                    "source": "Haber",
                }
            ],
            "location_overrides",
        ),
        (
            "settlement_matching.location_overrides",
            [
                {
                    "tuik_code": "1",
                    "tuik_kind": "köy",
                    "lat": 37,
                    "lon": 28,
                    "reason": "Maden ocağı",
                    "source": "H 2011",
                },
                {
                    "tuik_code": "1",
                    "tuik_kind": "köy",
                    "lat": 37,
                    "lon": 28,
                    "reason": "Maden ocağı",
                    "source": "H 2011",
                },
            ],
            "aynı TÜİK kodunu",
        ),
        ("settlement_matching.location_override_max_shift_km", 0, "max_shift_km"),
        ("households.average_size_by_province", {"Muğla": 0}, "households"),
        ("road_graph.class_aliases", {"trunk_link": "hovercraft"}, "class_aliases"),
        ("road_graph.excluded_highway_classes", ["path", "primary"], "Dışlanan"),
        ("road_graph.max_counted_exits", 0, "max_counted_exits"),
    ],
)
def test_rule_violations_name_the_offending_field(
    repo_config_dict: dict[str, Any],
    write_config: WriteConfig,
    dotted_path: str,
    value: Any,
    expected_location: str,
) -> None:
    path = write_config(_break(repo_config_dict, dotted_path, value))

    with pytest.raises(ConfigurationError) as error:
        load_analysis_config(path)

    assert expected_location in str(error.value)


def test_cova_table_must_start_at_one(
    repo_config_dict: dict[str, Any], write_config: WriteConfig
) -> None:
    _break(repo_config_dict, "cova_min_exits.0.min_households", 2)

    with pytest.raises(ConfigurationError, match="1 haneden"):
        load_analysis_config(write_config(repo_config_dict))


def test_cova_min_exits_must_increase(
    repo_config_dict: dict[str, Any], write_config: WriteConfig
) -> None:
    _break(repo_config_dict, "cova_min_exits.1.min_exits", 1)

    with pytest.raises(ConfigurationError, match="artarak"):
        load_analysis_config(write_config(repo_config_dict))


def test_unknown_keys_are_rejected(
    repo_config_dict: dict[str, Any], write_config: WriteConfig
) -> None:
    repo_config_dict["safe_zone"]["min_distanse_km"] = 2.0  # yazım hatası

    with pytest.raises(ConfigurationError, match="min_distanse_km"):
        load_analysis_config(write_config(repo_config_dict))


def test_loaded_config_is_immutable() -> None:
    config = load_analysis_config(REPO_CONFIG_PATH)

    with pytest.raises(ValueError, match="frozen"):
        config.config_version = "değişti"  # type: ignore[misc]


def test_households_and_matching_rules_are_exposed() -> None:
    config = load_analysis_config(REPO_CONFIG_PATH)

    # Değerler TÜİK tablosundan gelir (D-091); ayar yalnızca geçersiz kılma içindir.
    assert config.households.average_size_by_province == {}
    assert config.households.average_size("Atlantis") is None
    rules = matching_rules(config.settlement_matching)
    assert rules.place_types[0] == "village"
    assert rules.hamlet_types == {"hamlet", "isolated_dwelling"}


def test_road_class_resolution() -> None:
    rules = load_analysis_config(REPO_CONFIG_PATH).road_graph

    assert rules.road_class("primary_link") == "primary"
    assert rules.road_class("living_street") == "residential"
    assert rules.road_class("footway") is None
    assert rules.road_class("construction") is None


def test_star_means_all_provinces_and_stands_alone() -> None:
    assert StudyArea(provinces=["*"]).all_provinces
    assert not StudyArea(provinces=["Muğla"]).all_provinces
    with pytest.raises(ValueError, match="tüm iller"):
        StudyArea(provinces=["*", "Muğla"])


def test_fire_prone_weights_must_use_corine_codes(
    repo_config_dict: dict[str, Any], tmp_path: Path
) -> None:
    repo_config_dict["forest"]["fire_prone_weights"] = {12: 1.0}
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump(repo_config_dict, allow_unicode=True), encoding="utf-8")

    with pytest.raises(ConfigurationError, match="CORINE"):
        load_analysis_config(path)
