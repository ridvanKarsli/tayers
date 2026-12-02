"""Cova (2005) asgari çıkış tablosu ve yük ölçütleri (Şartname Bölüm 7.2)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CovaRule:
    """Tablonun bir satırı; ``max_households`` / ``max_households_per_exit`` boşsa sınırsız."""

    min_households: int
    max_households: int | None
    min_exits: int
    max_households_per_exit: int | None


@dataclass(frozen=True, slots=True)
class CovaAssessment:
    """Gereken çıkış sayısı ve tablonun karşılanıp karşılanmadığı."""

    required_exits: int
    deficit: bool


def assess(households: int, exits: int, rules: Sequence[CovaRule]) -> CovaAssessment | None:
    """Hane sayısı tablonun dışındaysa (0 hane) ``None``.

    Eksiklik: çıkış sayısı asgarinin altında ya da çıkış başına hane sınırın üstünde.
    """
    rule = next(
        (
            r
            for r in rules
            if r.min_households <= households
            and (r.max_households is None or households <= r.max_households)
        ),
        None,
    )
    if rule is None:
        return None
    over_loaded = rule.max_households_per_exit is not None and (
        exits == 0 or households / exits > rule.max_households_per_exit
    )
    return CovaAssessment(rule.min_exits, exits < rule.min_exits or over_loaded)
