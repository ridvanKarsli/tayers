"""Kesilmiş OSM dosyasından yerleri ve binaları okur (``OsmFeatureSource`` portu, pyosmium)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Final

import osmium

from tayers_analysis.settlements.application.ports import OsmFeatures
from tayers_analysis.settlements.domain.settlement import OsmElement, OsmPlace
from tayers_analysis.shared.application.errors import (
    InputDataError,
)
from tayers_analysis.shared.domain.geo import Coordinate

_PLACE: Final = "place"


_BUILDING: Final = "building"
# Ad yerine yazılmış yer tutucular (OSM'de örn. Manavgat'ta name=None bir mezra); adsız sayılır.
_PLACEHOLDER_NAMES: Final = frozenset({"none", "null", "nan", "undefined", "unknown", "-", "?"})


class PyosmiumFeatureReader:
    """``OsmFeatureSource`` portunun pyosmium uygulaması."""

    def read(self, path: Path, place_types: Sequence[str], name_tags: Sequence[str]) -> OsmFeatures:
        """Adı olan ``place_types`` yerleri ve tüm binaların ağırlık merkezleri.

        Alan olarak çizilmiş yerlerin ve binaların konumu, köşe noktalarının ortalamasıdır.
        Çoklu poligon (relation) binalar alınmaz; Türkiye'de oranları binde birin altındadır.
        """
        wanted = frozenset(place_types)
        places: list[OsmPlace] = []
        buildings: list[Coordinate] = []
        processor = (
            osmium.FileProcessor(str(path), osmium.osm.NODE | osmium.osm.WAY)
            .with_locations()
            .with_filter(osmium.filter.KeyFilter(_PLACE, _BUILDING))
        )
        try:
            for element in processor:
                if isinstance(element, osmium.osm.Node):
                    location = _node_location(element)
                    kind = OsmElement.NODE
                elif isinstance(element, osmium.osm.Way):
                    location = _way_centroid(element)
                    kind = OsmElement.WAY
                else:  # pragma: no cover - süzgeç yalnızca düğüm ve yol geçirir.
                    continue
                if location is None:
                    continue
                place_type = element.tags.get(_PLACE)
                if place_type in wanted:
                    names = _names(element.tags, name_tags)
                    if names:
                        places.append(
                            OsmPlace(kind, element.id, place_type, names[0], location, names[1:])
                        )
                elif kind is OsmElement.WAY and _BUILDING in element.tags:
                    buildings.append(location)
        except RuntimeError as error:
            raise InputDataError(f"OSM kesiti okunamadı ({path.name}): {error}") from error
        return OsmFeatures(places=places, buildings=buildings)


def _names(tags: osmium.osm.TagList, name_tags: Sequence[str]) -> tuple[str, ...]:
    """Ad etiketlerindeki tüm adlar, ``name_tags`` sırasıyla; ilki birincil addır."""
    names: list[str] = []
    for key in name_tags:
        for value in (tags.get(key) or "").split(";"):
            text = value.strip()
            if text and text.casefold() not in _PLACEHOLDER_NAMES and text not in names:
                names.append(text)
    return tuple(names)


def _node_location(node: osmium.osm.Node) -> Coordinate | None:
    location = node.location
    return Coordinate(location.lon, location.lat) if location.valid() else None


def _way_centroid(way: osmium.osm.Way) -> Coordinate | None:
    refs = list(way.nodes)
    if len(refs) > 1 and refs[0].ref == refs[-1].ref:
        refs = refs[:-1]  # Kapalı yolun ilk ve son düğümü aynıdır.
    valid = [r.location for r in refs if r.location.valid()]
    if not valid:
        return None
    return Coordinate(
        sum(loc.lon for loc in valid) / len(valid), sum(loc.lat for loc in valid) / len(valid)
    )
