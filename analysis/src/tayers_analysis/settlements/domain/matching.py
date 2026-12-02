"""TÜİK kayıtlarını OpenStreetMap yerleriyle eşleştirme kuralları (Şartname Bölüm 7.1).

Sıra:

1. **Birebir ad**: TÜİK'in bildirdiği ilçede (ve sınır çizgisindeki hatalar için küçük bir
   payla çevresinde), normalleştirilmiş adı birebir tutan yer. Nokta ilçe sınırının dışındaysa
   ya da ad yalnızca OSM'deki takma adla (eski ad, alternatif ad) tutuyorsa eşleşme *bulanık*
   sayılır ve elle kontrol örneklemine girebilir.
2. **Bulanık ad**: Birinci turda eşleşmeyen kayıtlar için, aynı bölgede Levenshtein mesafesi en
   fazla ``max_name_distance`` olan ad.
3. Kalanlar **eşleşmeyen** olarak raporlanır.

Atama küresel ve **en iyidir** (D-055): her turda (kayıt, aday) çiftleri, ortak aday üzerinden
birbirine bağlı gruplara ayrılır; her grupta önce eşleşen kayıt sayısı en büyüklenir, sonra
toplam maliyet en küçüklenir (Macar algoritması). Bir kayda ve bir yere en fazla bir atama
yapılır. Maliyet, öncelik sırasıyla: ad mesafesi, ilçe dışında olmak, niteleyici uyumu, yalnızca
takma adla tutmak, yazımın birebir olmaması, yer türü, niteleyicideki yere uzaklık.

Niteleyici: TÜİK eş adlı yerleri parantezle ayırır ("Yeniköy (Yerkesik)"); niteleyicisiz kayıt
merkezdekidir. OSM'de aynı bilgi ad etiketlerinde durur ("Yeniköy Karaova", "Merkez Yeniköy").
Uyuşan niteleyici tercih edilir, çelişen cezalandırılır; eşitlikte niteleyicinin adını taşıyan
yere (ör. Yerkesik) yakın aday seçilir.

Açgözlü atama burada yanılıyordu: ilçesinde iki "Çamlıca" adayı olan kayıt, komşu ilçedeki
tek adaylı "Çamlıca"nın yerini alabiliyordu. Sonuç girdi sırasından bağımsızdır.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from tayers_analysis.settlements.domain.settlement import (
    LocatedPlace,
    MatchStatus,
    OsmPlace,
    RegisteredSettlement,
    SettlementKind,
    SettlementMatch,
)
from tayers_analysis.shared.domain.geo import Area, Coordinate
from tayers_analysis.shared.domain.naming import (
    levenshtein,
    literal_name_key,
    name_qualifier,
    qualifier_words,
    settlement_name_keys,
)

_CENTRAL: frozenset[str] = frozenset({"merkez"})


_KM_PER_DEGREE = 111.32


# Maliyet basamakları: her ölçüt bir öncekinden kesinlikle daha az önemlidir.
_STEP = 1_000.0


_UNMATCHED_COST = _STEP**8  # Eşleşmemek her çiftten pahalıdır: önce eşleşme sayısı.


@dataclass(frozen=True, slots=True)
class MatchingRules:
    """Eşleştirme kuralları.

    ``place_types``: Aday yer türleri, tercih sırasıyla (aynı adı taşıyan bir ``village`` ile
    bir ``hamlet`` varsa köy tercih edilir). ``hamlet_types``: TÜİK'te karşılığı yoksa
    "nüfusu bilinmeyen mezra" olarak gösterilecek türler.
    """

    max_name_distance: int
    place_types: tuple[str, ...]
    hamlet_types: frozenset[str]

    def __post_init__(self) -> None:
        if self.max_name_distance < 0:
            raise ValueError("max_name_distance negatif olamaz.")
        if not self.place_types:
            raise ValueError("En az bir aday yer türü gerekir.")
        if not self.hamlet_types <= set(self.place_types):
            raise ValueError("Mezra türleri aday yer türleri arasında olmalıdır.")

    def rank(self, place: OsmPlace) -> int:
        """Yer türünün tercih sırası (küçük olan önce)."""
        return self.place_types.index(place.place_type)


@dataclass(frozen=True, slots=True)
class MatchingResult:
    """Eşleştirmenin tüm çıktısı."""

    matches: tuple[SettlementMatch, ...]
    hamlets: tuple[LocatedPlace, ...]
    unused_places: tuple[LocatedPlace, ...]


@dataclass(frozen=True, slots=True)
class _Candidate:
    place: OsmPlace
    primary: frozenset[str]
    aliases: frozenset[str]
    inside: bool
    literal: str  # Birincil adın ek atılmamış anahtarı.


@dataclass(frozen=True, slots=True)
class _Pair:
    record: RegisteredSettlement
    candidate: _Candidate
    distance: int
    via_alias: bool
    qualifier: int  # 0 uyuşuyor, 1 bilgi yok, 2 çelişiyor
    anchor_km: float  # Niteleyicideki yere uzaklık (yer bilinmiyorsa 0).

    def standing(self) -> tuple[int, bool, bool, int]:
        """Eşdeğer aday sayımında kullanılan sıra (D-045)."""
        return (self.distance, self.candidate.inside, self.via_alias, self.qualifier)

    def cost(self, rules: MatchingRules) -> float:
        place = self.candidate.place
        literal = self.candidate.literal == literal_name_key(self.record.name)
        steps = (
            self.distance,
            not self.candidate.inside,
            self.qualifier,
            self.via_alias,
            not literal,
            rules.rank(place),
        )
        cost = sum(float(value) * _STEP ** (len(steps) - i) for i, value in enumerate(steps))
        return cost + min(self.anchor_km, _STEP - 1)


class SettlementMatcher:
    """Eşleştirme kurallarını uygulayan domain servisi (G/Ç yapmaz)."""

    def __init__(self, rules: MatchingRules) -> None:
        self._rules = rules

    def match(
        self,
        registered: Iterable[RegisteredSettlement],
        places: Iterable[OsmPlace],
        districts: Mapping[str, Area],
    ) -> MatchingResult:
        """TÜİK kayıtlarını yerlerle eşleştirir.

        ``districts``: TÜİK ilçe adı → ilçe alanı. Kayıtların tüm ilçeleri burada olmalıdır.
        """
        records = sorted(registered, key=lambda r: (r.district, r.key))
        missing = sorted({r.district for r in records} - set(districts))
        if missing:
            raise ValueError(f"Sınırı bilinmeyen ilçeler: {', '.join(missing)}")
        eligible = [p for p in places if p.place_type in self._rules.place_types]
        pools = {name: _pool(area, eligible) for name, area in districts.items()}

        decided: dict[str, SettlementMatch] = {}
        taken: set[int] = set()
        exact = [p for r in records for p in self._exact_pairs(r, pools[r.district])]
        self._assign(exact, decided, taken)
        remaining = [r for r in records if r.key not in decided]
        fuzzy = [
            pair
            for r in remaining
            for pair in self._fuzzy_pairs(r, pools[r.district])
            if pair.candidate.place.osm_id not in taken
        ]
        self._assign(fuzzy, decided, taken)

        hamlets, unused = self._leftovers(eligible, districts, taken)
        return MatchingResult(
            matches=tuple(
                decided.get(r.key)
                or SettlementMatch(registered=r, place=None, status=MatchStatus.UNMATCHED)
                for r in records
            ),
            hamlets=hamlets,
            unused_places=unused,
        )

    # -- aday çiftleri -------------------------------------------------------------------

    @staticmethod
    def _exact_pairs(record: RegisteredSettlement, pool: Sequence[_Candidate]) -> list[_Pair]:
        target = settlement_name_keys(record.name)
        context = _QualifierContext.of(record, pool)
        pairs = []
        for candidate in pool:
            if target & candidate.primary:
                pairs.append(context.pair(candidate, 0, via_alias=False))
            elif target & candidate.aliases:
                pairs.append(context.pair(candidate, 0, via_alias=True))
        return pairs

    def _fuzzy_pairs(self, record: RegisteredSettlement, pool: Sequence[_Candidate]) -> list[_Pair]:
        target = settlement_name_keys(record.name)
        limit = self._rules.max_name_distance
        context = _QualifierContext.of(record, pool)
        pairs = []
        for candidate in pool:
            primary = _distance(target, candidate.primary, limit)
            alias = _distance(target, candidate.aliases, limit)
            distance = min(primary, alias)
            if distance <= limit:
                pairs.append(context.pair(candidate, distance, via_alias=alias < primary))
        return pairs

    def _assign(
        self, pairs: list[_Pair], decided: dict[str, SettlementMatch], taken: set[int]
    ) -> None:
        """En iyi atama: her grupta önce eşleşme sayısı, sonra toplam maliyet."""
        chosen = [pair for group in _groups(pairs) for pair in _optimal(group, self._rules)]
        assigned = {pair.candidate.place.osm_id for pair in chosen} | taken
        for pair in chosen:
            place = pair.candidate.place
            # Aynı ilçede eşit derecede iyi ikinci bir yer boşta kalıyorsa seçim belirsizdir:
            # kayıt "bulanık" sayılır ve elle kontrol örneklemine girebilir (D-045).
            alternatives = sum(
                1
                for other in pairs
                if other.record is pair.record
                and other.standing() == pair.standing()
                and other.candidate.place.osm_id not in assigned
            )
            taken.add(place.osm_id)
            exact = (
                pair.distance == 0
                and pair.candidate.inside
                and not pair.via_alias
                and alternatives == 0
            )
            decided[pair.record.key] = SettlementMatch(
                registered=pair.record,
                place=place,
                status=MatchStatus.EXACT if exact else MatchStatus.FUZZY,
                name_distance=pair.distance,
                outside_district=not pair.candidate.inside,
                alternatives=alternatives,
                via_alias=pair.via_alias,
            )

    def _leftovers(
        self, places: Sequence[OsmPlace], districts: Mapping[str, Area], taken: set[int]
    ) -> tuple[tuple[LocatedPlace, ...], tuple[LocatedPlace, ...]]:
        """Eşleşmeyen yerler: mezralar ayrı yerleşim olur, diğerleri elle kontrole gider."""
        hamlets: list[LocatedPlace] = []
        unused: list[LocatedPlace] = []
        for place in sorted(places, key=lambda p: p.osm_id):
            if place.osm_id in taken:
                continue
            district = next(
                (name for name, area in sorted(districts.items()) if area.contains(place.location)),
                None,
            )
            if district is None:
                continue  # İl dışında: başka ilin yeri.
            located = LocatedPlace(place, district)
            (hamlets if place.place_type in self._rules.hamlet_types else unused).append(located)
        return tuple(hamlets), tuple(unused)


def _pool(area: Area, places: Sequence[OsmPlace]) -> list[_Candidate]:
    pool = []
    for place in places:
        if not area.is_near(place.location):
            continue
        primary = settlement_name_keys(place.name)
        aliases = frozenset(k for alias in place.aliases for k in settlement_name_keys(alias))
        if primary or aliases:
            pool.append(
                _Candidate(
                    place,
                    primary,
                    aliases - primary,
                    inside=area.contains(place.location),
                    literal=literal_name_key(place.name),
                )
            )
    return pool


@dataclass(frozen=True, slots=True)
class _QualifierContext:
    """Bir kaydın niteleyicisi ve niteleyicinin adını taşıyan yerler (çapa)."""

    record: RegisteredSettlement
    base_keys: frozenset[str]
    expected: frozenset[str]
    anchors: tuple[Coordinate, ...]

    @classmethod
    def of(cls, record: RegisteredSettlement, pool: Sequence[_Candidate]) -> _QualifierContext:
        qualifier = name_qualifier(record.name)
        keys = frozenset(k for word in qualifier for k in settlement_name_keys(word))
        anchors = tuple(
            c.place.location for c in pool if keys and (c.primary & keys or c.aliases & keys)
        )
        return cls(record, settlement_name_keys(record.name), qualifier or _CENTRAL, anchors)

    def pair(self, candidate: _Candidate, distance: int, *, via_alias: bool) -> _Pair:
        place = candidate.place
        found = frozenset(
            word
            for name in (place.name, *place.aliases)
            for word in qualifier_words(name, self.base_keys)
        )
        if not found:
            qualifier = 1
        elif found & self.expected:
            qualifier = 0
        else:
            qualifier = 2
        anchor_km = min((_km(place.location, a) for a in self.anchors), default=0.0)
        return _Pair(self.record, candidate, distance, via_alias, qualifier, anchor_km)


def _km(first: Coordinate, second: Coordinate) -> float:
    """Kısa mesafeler için eşdikdörtgen yaklaşım (km)."""
    x = (first.lon - second.lon) * math.cos(math.radians((first.lat + second.lat) / 2))
    return math.hypot(x, first.lat - second.lat) * _KM_PER_DEGREE


def _groups(pairs: Sequence[_Pair]) -> list[list[_Pair]]:
    """Ortak kayıt ya da aday üzerinden birbirine bağlı çift grupları (birleşim-bul)."""
    parent: dict[tuple[str, str | int], tuple[str, str | int]] = {}

    def root(node: tuple[str, str | int]) -> tuple[str, str | int]:
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for pair in pairs:
        a = root(("r", pair.record.key))
        b = root(("p", pair.candidate.place.osm_id))
        if a != b:
            parent[max(a, b)] = min(a, b)
    groups: dict[tuple[str, str | int], list[_Pair]] = defaultdict(list)
    for pair in pairs:
        groups[root(("r", pair.record.key))].append(pair)
    return [groups[key] for key in sorted(groups, key=str)]


def _optimal(pairs: Sequence[_Pair], rules: MatchingRules) -> list[_Pair]:
    """Bir grubun en iyi ataması: eşleşme sayısı en büyük, toplam maliyet en küçük."""
    records = sorted({p.record.key for p in pairs})
    places = sorted({p.candidate.place.osm_id for p in pairs})
    by_cell = {(p.record.key, p.candidate.place.osm_id): p for p in pairs}
    row_of = {code: i for i, code in enumerate(records)}
    col_of = {osm_id: j for j, osm_id in enumerate(places)}
    # Her kayda kendine ait bir "eşleşmeme" sütunu: kayıt sayısı ≤ sütun sayısı.
    width = len(places) + len(records)
    forbidden = _UNMATCHED_COST * 10
    costs = [[forbidden] * width for _ in records]
    for (code, osm_id), pair in by_cell.items():
        costs[row_of[code]][col_of[osm_id]] = pair.cost(rules)
    for i in range(len(records)):
        costs[i][len(places) + i] = _UNMATCHED_COST
    chosen = []
    for i, j in enumerate(_hungarian(costs)):
        if j < len(places):
            chosen.append(by_cell[(records[i], places[j])])
    return chosen


def _hungarian(costs: list[list[float]]) -> list[int]:
    """Dikdörtgen (satır ≤ sütun) atama problemi; her satırın sütununu döndürür.

    Kuhn-Munkres'in potansiyelli O(n²·m) biçimi. Gruplar küçüktür (aynı adı taşıyan birkaç kayıt
    ve aday); saf Python yeterlidir ve domain dış kütüphaneye bağımlı kalmaz.
    """
    rows, cols = len(costs), len(costs[0]) if costs else 0
    state = _Potentials(rows, cols)
    for row in range(1, rows + 1):
        state.add_row(costs, row)
    result = [0] * rows
    for j in range(1, cols + 1):
        if state.owner[j]:
            result[state.owner[j] - 1] = j - 1
    return result


class _Potentials:
    """Macar algoritmasının durumu: satır/sütun potansiyelleri ve sütun sahipleri (1 tabanlı)."""

    def __init__(self, rows: int, cols: int) -> None:
        self.u = [0.0] * (rows + 1)
        self.v = [0.0] * (cols + 1)
        self.owner = [0] * (cols + 1)  # 0 = boş sütun
        self.cols = cols

    def add_row(self, costs: list[list[float]], row: int) -> None:
        """Satırı, artırma yolu bularak atamaya ekler."""
        self.owner[0] = row
        column = 0
        best = [math.inf] * (self.cols + 1)
        used = [False] * (self.cols + 1)
        way = [0] * (self.cols + 1)
        while self.owner[column] != 0:
            used[column] = True
            current = self.owner[column]
            delta, nxt = math.inf, 0
            for j in range(1, self.cols + 1):
                if used[j]:
                    continue
                reduced = costs[current - 1][j - 1] - self.u[current] - self.v[j]
                if reduced < best[j]:
                    best[j], way[j] = reduced, column
                if best[j] < delta:
                    delta, nxt = best[j], j
            for j in range(self.cols + 1):
                if used[j]:
                    self.u[self.owner[j]] += delta
                    self.v[j] -= delta
                else:
                    best[j] -= delta
            column = nxt
        while column:
            previous = way[column]
            self.owner[column] = self.owner[previous]
            column = previous


def _distance(targets: frozenset[str], names: frozenset[str], limit: int) -> int:
    return min(
        (levenshtein(target, name, limit) for target in targets for name in names),
        default=limit + 1,
    )


def is_rural(match: SettlementMatch, rural_place_types: frozenset[str]) -> bool:
    """Kayıt kırsal mı?

    TÜİK köyleri kırsaldır. Büyükşehirlerde eski köyler 2014'ten beri "mahalle" olarak kayıtlı
    olduğundan TÜİK türü yetmez; mahalle, OSM'de köy/mezra olarak işaretli bir yerle
    eşleşmişse kırsal sayılır (DECISIONS D-034).
    """
    if match.registered.kind is SettlementKind.VILLAGE:
        return True
    return match.place is not None and match.place.place_type in rural_place_types


@dataclass(frozen=True, slots=True)
class MatchingSummary:
    """Kabul ölçütü için sayımlar (Şartname Bölüm 7.1).

    Kırsal payda temkinlidir: eşleşmeyen köyler her zaman paydadadır. Eşleşmeyen mahallenin
    kırsal olup olmadığı OSM türünden anlaşılamaz:

    * Büyükşehirlerde (TÜİK'te hiç köy kaydı yok) eski köyler de mahalledir; eşleşmeyen mahalle
      kırsal paydaya eklenir, oran olduğundan yüksek görünemez.
    * Diğer illerde kırsal birimler köydür; mahalleler belediye sınırı içindedir (ilçe ve belde
      merkezleri). Eşleşmeyen mahalle kırsal paydaya eklenmez (D-096).
    """

    total: int
    exact: int
    fuzzy: int
    unmatched: int
    rural_total: int
    rural_matched: int

    @classmethod
    def of(
        cls, matches: Sequence[SettlementMatch], rural_place_types: frozenset[str]
    ) -> MatchingSummary:
        """Eşleşme listesinden özet üretir."""
        has_villages = any(m.registered.kind is SettlementKind.VILLAGE for m in matches)

        def counts(match: SettlementMatch) -> bool:
            if match.status is not MatchStatus.UNMATCHED:
                return is_rural(match, rural_place_types)
            return match.registered.kind is SettlementKind.VILLAGE or not has_villages

        rural = [m for m in matches if counts(m)]
        return cls(
            total=len(matches),
            exact=sum(1 for m in matches if m.status is MatchStatus.EXACT),
            fuzzy=sum(1 for m in matches if m.status is MatchStatus.FUZZY),
            unmatched=sum(1 for m in matches if m.status is MatchStatus.UNMATCHED),
            rural_total=len(rural),
            rural_matched=sum(1 for m in rural if m.status is not MatchStatus.UNMATCHED),
        )

    @property
    def rural_match_rate(self) -> float:
        """Kırsal birimlerin eşleşme oranı (kayıt yoksa 0)."""
        return self.rural_matched / self.rural_total if self.rural_total else 0.0

    def meets(self, min_match_rate: float) -> bool:
        """Kabul eşiğinin eşleşme oranı kısmı sağlanıyor mu?

        Bulanık eşleşmelerin hata oranı ancak elle kontrolle bilinebilir; o kısım rapordaki
        örneklem doldurulunca değerlendirilir.
        """
        return self.rural_total > 0 and self.rural_match_rate >= min_match_rate


def review_sample(
    matches: Sequence[SettlementMatch], size: int, seed: int
) -> list[SettlementMatch]:
    """Elle kontrol için bulanık eşleşmelerden tekrarlanabilir rastgele örneklem."""
    fuzzy = sorted((m for m in matches if m.status is MatchStatus.FUZZY), key=_review_order)
    if len(fuzzy) <= size:
        return fuzzy
    return sorted(random.Random(seed).sample(fuzzy, size), key=_review_order)


def _review_order(match: SettlementMatch) -> tuple[str, str]:
    """Kontrol örnekleminin sırası: TÜİK kodu, sonra tür (köy ve mahalle aynı kodu taşıyabilir)."""
    return (match.registered.tuik_code, match.registered.kind.value)
