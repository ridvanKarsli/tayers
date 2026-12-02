import pytest

from tayers_analysis.shared.domain.errors import InvalidSchemaVersionError
from tayers_analysis.shared.domain.schema import SchemaCompatibility, SchemaVersion


class TestSchemaVersionParse:
    @pytest.mark.parametrize(
        ("text", "parts"),
        [("1", (1,)), ("1.1", (1, 1)), (" 2.0.3 ", (2, 0, 3)), ("1.0", (1,)), ("0", (0,))],
    )
    def test_parses_valid_flyway_versions(self, text: str, parts: tuple[int, ...]) -> None:
        assert SchemaVersion.parse(text).parts == parts

    @pytest.mark.parametrize("text", ["", "v1", "1.", ".1", "1..2", "1.a", "-1"])
    def test_rejects_invalid_text(self, text: str) -> None:
        with pytest.raises(InvalidSchemaVersionError):
            SchemaVersion.parse(text)

    def test_renders_canonical_text(self) -> None:
        assert str(SchemaVersion.parse("1.10.0")) == "1.10"


class TestSchemaVersionOrdering:
    def test_compares_numerically_not_lexically(self) -> None:
        assert SchemaVersion.parse("1.10") > SchemaVersion.parse("1.9")

    def test_trailing_zeros_are_equal(self) -> None:
        assert SchemaVersion.parse("1") == SchemaVersion.parse("1.0.0")

    def test_comparison_with_other_types_is_not_supported(self) -> None:
        with pytest.raises(TypeError):
            _ = SchemaVersion.parse("1") < "2"  # type: ignore[operator]  # bilerek yanlış tür


class TestSchemaCompatibility:
    @pytest.mark.parametrize(
        ("expected", "actual", "compatibility"),
        [
            ("1", "1", SchemaCompatibility.COMPATIBLE),
            ("2", "1", SchemaCompatibility.DATABASE_BEHIND),
            ("1", "1.1", SchemaCompatibility.DATABASE_AHEAD),
        ],
    )
    def test_evaluates_exact_match_rule(
        self, expected: str, actual: str, compatibility: SchemaCompatibility
    ) -> None:
        result = SchemaCompatibility.evaluate(
            SchemaVersion.parse(expected), SchemaVersion.parse(actual)
        )
        assert result is compatibility
