"""geoBoundaries il (ADM1) ve ilçe (ADM2) GeoJSON dosyalarının okuyucusu (``BoundaryFileReader``).

geoBoundaries ilçe dosyasında ilin adı yoktur; bir ilçe, temsil noktası (her zaman poligonun
içinde kalan nokta) ilin sınırı içindeyse o ile aittir. Bütün Türkiye bir kez okunur ve kaynak
tablosuna yazılır (D-080); hiçbir ile düşmeyen ya da bir ilde iki kez geçen ilçe hata verir.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final

from shapely import prepared
from shapely.errors import ShapelyError
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.geometry.base import BaseGeometry

from tayers_analysis.shared.application.errors import InputDataError
from tayers_analysis.sources.domain.boundaries import BoundaryLevel, BoundaryRecord

_NAME_PROPERTY: Final = "shapeName"


class GeoBoundariesFileReader:
    """Bütün il ve ilçe sınırlarını okur."""

    def read_all(self, adm1: Path, adm2: Path) -> list[BoundaryRecord]:
        """İller ve ilçeler; ilçenin ili sınır içerme ile bulunur."""
        provinces: dict[str, BaseGeometry] = {}
        for feature in _features(adm1):
            name = _name(feature)
            if name in provinces:
                raise InputDataError(f"{adm1.name}: '{name}' ili iki kez geçiyor.")
            provinces[name] = _geometry(feature, adm1)
        if not provinces:
            raise InputDataError(f"{adm1.name}: il bulunamadı.")
        prepared_provinces = [(name, prepared.prep(g)) for name, g in provinces.items()]
        records = [
            BoundaryRecord(BoundaryLevel.PROVINCE, name, name, _wkt(geometry))
            for name, geometry in provinces.items()
        ]
        seen: set[tuple[str, str]] = set()
        orphans: list[str] = []
        for feature in _features(adm2):
            name = _name(feature)
            geometry = _geometry(feature, adm2)
            point = geometry.representative_point()
            province = next((p for p, inside in prepared_provinces if inside.covers(point)), None)
            if province is None:
                orphans.append(name)
                continue
            if (province, name) in seen:
                raise InputDataError(
                    f"{adm2.name}: '{province}' içinde '{name}' ilçesi iki kez var."
                )
            seen.add((province, name))
            records.append(BoundaryRecord(BoundaryLevel.DISTRICT, province, name, _wkt(geometry)))
        if orphans:
            raise InputDataError(
                f"{adm2.name}: şu ilçeler hiçbir ilin içinde değil: {', '.join(sorted(orphans))}"
            )
        return records


def _features(path: Path) -> list[dict[str, Any]]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise InputDataError(f"Sınır dosyası okunamadı ({path.name}): {error}") from error
    features = document.get("features") if isinstance(document, dict) else None
    if not isinstance(features, list):
        raise InputDataError(f"{path.name} bir GeoJSON FeatureCollection değil.")
    return features


def _name(feature: dict[str, Any]) -> str:
    return str(feature.get("properties", {}).get(_NAME_PROPERTY, "")).strip()


def _geometry(feature: dict[str, Any], path: Path) -> BaseGeometry:
    try:
        geometry = shape(feature["geometry"])
    except (KeyError, TypeError, ValueError, AttributeError, ShapelyError) as error:
        raise InputDataError(f"{path.name}: '{_name(feature)}' geometrisi okunamadı.") from error
    geometry = geometry if geometry.is_valid else geometry.buffer(0)
    if geometry.geom_type not in {"Polygon", "MultiPolygon"}:
        raise InputDataError(f"{path.name}: '{_name(feature)}' poligon değil.")
    return geometry


def _wkt(geometry: BaseGeometry) -> str:
    if isinstance(geometry, Polygon):
        geometry = MultiPolygon([geometry])
    return str(geometry.wkt)
