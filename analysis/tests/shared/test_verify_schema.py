import pytest

from tayers_analysis.shared.application.errors import SchemaNotInitializedError
from tayers_analysis.shared.application.verify_schema import VerifySchemaCompatibility
from tayers_analysis.shared.domain.schema import SchemaCompatibility, SchemaVersion


class FakeSchemaVersionReader:
    """SchemaVersionReader portunun bellek içi sahtesi."""

    def __init__(self, version: str | None) -> None:
        self._version = version

    def read_current_version(self) -> SchemaVersion:
        if self._version is None:
            raise SchemaNotInitializedError("boş")
        return SchemaVersion.parse(self._version)


def _use_case(database_version: str | None, expected: str = "1") -> VerifySchemaCompatibility:
    return VerifySchemaCompatibility(
        reader=FakeSchemaVersionReader(database_version),
        expected=SchemaVersion.parse(expected),
    )


def test_reports_compatible_when_versions_match() -> None:
    result = _use_case("1").execute()

    assert result.is_compatible
    assert result.compatibility is SchemaCompatibility.COMPATIBLE
    assert str(result.actual) == "1"


def test_reports_incompatible_when_database_is_behind() -> None:
    result = _use_case("1", expected="2").execute()

    assert not result.is_compatible
    assert result.compatibility is SchemaCompatibility.DATABASE_BEHIND


def test_propagates_not_initialized_error() -> None:
    with pytest.raises(SchemaNotInitializedError):
        _use_case(None).execute()
