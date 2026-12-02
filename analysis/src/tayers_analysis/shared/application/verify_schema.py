"""Kullanım senaryosu: veritabanı şemasının analiz motoruyla uyumunu doğrula.

Şartname Bölüm 6.1/5: "Analiz motoru başlarken flyway_schema_history
tablosundan şema sürümünü okur; beklediği sürüm değilse hata verip durur."
"""

from dataclasses import dataclass

from tayers_analysis.shared.application.ports import SchemaVersionReader
from tayers_analysis.shared.domain.schema import SchemaCompatibility, SchemaVersion


@dataclass(frozen=True, slots=True)
class SchemaCheckResult:
    """Şema kontrolünün sonucu."""

    expected: SchemaVersion
    actual: SchemaVersion
    compatibility: SchemaCompatibility

    @property
    def is_compatible(self) -> bool:
        """Analiz motoru bu veritabanına güvenle yazabilir mi?"""
        return self.compatibility is SchemaCompatibility.COMPATIBLE


class VerifySchemaCompatibility:
    """Veritabanındaki şema sürümünü beklenen sürümle karşılaştırır."""

    def __init__(self, reader: SchemaVersionReader, expected: SchemaVersion) -> None:
        self._reader = reader
        self._expected = expected

    def execute(self) -> SchemaCheckResult:
        """Kontrolü çalıştırır; karar vermeyi çağırana bırakır."""
        actual = self._reader.read_current_version()
        return SchemaCheckResult(
            expected=self._expected,
            actual=actual,
            compatibility=SchemaCompatibility.evaluate(self._expected, actual),
        )
