"""Yerleşim adlarının karşılaştırılabilir biçime getirilmesi (Şartname Bölüm 7.1).

TÜİK ve OpenStreetMap aynı köyü farklı yazabilir: "Akçaalan Mah.", "Akçaalan Mahallesi",
"AKÇAALAN", "Akçaalan (Merkez)", "Yeni Köy" / "Yeniköy". Karşılaştırmadan önce ikisi de aynı
kurallarla normalleştirilir:

* Unicode NFC (ayrık yazılmış "c + ¸" ile hazır "ç" aynı harf olur).
* Türkçe küçük harf (``I → ı``, ``İ → i``; Python'un ``lower()`` işlevi bunu yanlış yapar).
* Parantez içindeki açıklamalar atılır ("(Merkez)", "(Merkez Bucağı)").
* Şapkalı harfler sadeleştirilir (``â → a``, ``î → i``, ``û → u``).
* Noktalama boşluğa çevrilir; yerleşim türü ekleri ("köyü", "mahallesi", "mah.") atılır.

Türkçe harfler (ç, ğ, ı, ö, ş, ü) korunur: "Çay" ile "Cay" farklı yerler olabilir. Klavye
kaynaklı farkları bulanık eşleştirme (Levenshtein) yakalar.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

_TURKISH_UPPER_TO_LOWER: Final = str.maketrans({"I": "ı", "İ": "i"})


_CIRCUMFLEX: Final = str.maketrans({"â": "a", "î": "i", "û": "u"})


_PARENTHESES: Final = re.compile(r"\([^)]*\)")


_PUNCTUATION: Final = re.compile(r"[^\w\s]")


_SETTLEMENT_SUFFIXES: Final = re.compile(r"\b(?:köyü|köy|mahallesi|mahalle|mah|mh|mezrası|mezra)\b")


def _clean(name: str) -> str:
    text = unicodedata.normalize("NFC", name).translate(_TURKISH_UPPER_TO_LOWER).lower()
    text = _PARENTHESES.sub(" ", text)
    text = text.translate(_CIRCUMFLEX)
    return " ".join(_PUNCTUATION.sub(" ", text).split())


def normalize_settlement_name(name: str) -> str:
    """Adı okunabilir biçimde normalleştirir; geriye anlamlı bir şey kalmazsa ``""`` döner."""
    return " ".join(_SETTLEMENT_SUFFIXES.sub(" ", _clean(name)).split())


def settlement_name_keys(name: str) -> frozenset[str]:
    """Eşleştirme anahtarları: boşluksuz normal ad ve (ek bir kelimeyse) ekli hâli.

    "Yeni Köy" → {"yeni", "yeniköy"}; böylece OSM'deki "Yeniköy" ile birebir tutar.
    Boşluklar atılır: "Kazım Karabekir" ile "Kazımkarabekir" aynı anahtarı verir.
    """
    keys = {normalize_settlement_name(name).replace(" ", ""), _clean(name).replace(" ", "")}
    return frozenset(key for key in keys if key and normalize_settlement_name(name))


_QUALIFIER: Final = re.compile(r"\(([^)]*)\)")


# Niteleyicide anlam taşımayan idari sözcükler: "(Merkez Bucağı)" → {"merkez"}.
_QUALIFIER_STOPWORDS: Final = frozenset({"bucağı", "bucak", "beldesi", "belde", "ilçesi", "ilçe"})


def name_qualifier(name: str) -> frozenset[str]:
    """Parantez içindeki niteleyicinin sözcükleri: "Yeniköy (Karaova)" → {"karaova"}.

    TÜİK aynı ilçedeki eş adlı yerleri böyle ayırır; çoğunlukla eski bucak ya da köy adıdır.
    """
    words: set[str] = set()
    for inner in _QUALIFIER.findall(unicodedata.normalize("NFC", name)):
        words |= set(normalize_settlement_name(inner).split())
    return frozenset(words - _QUALIFIER_STOPWORDS)


def qualifier_words(name: str, base_keys: frozenset[str]) -> frozenset[str]:
    """Adda, temel adın dışında kalan niteleyici sözcükler (temel ad yoksa boş).

    "Karaova Bucağı Yeniköy" ve temel {"yeniköy"} → {"karaova"}; "Merkez Yeniköy" → {"merkez"}.
    Temel adı içermeyen takma adlar (ör. eski ad "Ceditköy") niteleyici sayılmaz.
    """
    words = normalize_settlement_name(name).split()
    joined = {"".join(words[i:j]) for i in range(len(words)) for j in range(i + 1, len(words) + 1)}
    if not joined & base_keys:
        return frozenset()
    # Temel adın parçası olan sözcükler ("Yeni Köy" yazımında "yeni") niteleyici değildir.
    base_words = {word for word in words if any(word in key for key in base_keys)}
    return frozenset(set(words) - base_words - _QUALIFIER_STOPWORDS)


def literal_name_key(name: str) -> str:
    """Ek atılmadan, boşluksuz normal ad: "Yeni" ile "Yeni Mahalle" burada ayrışır.

    Aynı anahtarı veren iki aday arasında, yazımı birebir aynı olanı seçmek için kullanılır.
    """
    return _clean(name).replace(" ", "")


def levenshtein(first: str, second: str, limit: int) -> int:
    """İki metin arasındaki düzenleme mesafesi.

    Mesafe ``limit`` değerini aşacaksa hesap erken kesilir ve ``limit + 1`` döner; eşleştirme
    yalnızca "eşikten küçük mü" sorusunu sorduğu için bu, binlerce karşılaştırmayı hızlandırır.
    """
    if limit < 0:
        raise ValueError("limit negatif olamaz.")
    if abs(len(first) - len(second)) > limit:
        return limit + 1
    previous = list(range(len(second) + 1))
    for row, first_char in enumerate(first, start=1):
        current = [row]
        for column, second_char in enumerate(second, start=1):
            current.append(
                min(
                    previous[column] + 1,
                    current[column - 1] + 1,
                    previous[column - 1] + (first_char != second_char),
                )
            )
        if min(current) > limit:
            return limit + 1
        previous = current
    return min(previous[-1], limit + 1)
