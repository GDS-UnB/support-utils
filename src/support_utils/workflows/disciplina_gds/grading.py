"""Politicas de mencao UnB, conversao de escala (0-100 <-> 0-10) e arredondamento exato (Decimal)."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

import pandas as pd

from .models import ScaleMode

DEFAULT_UNB_BOUNDARIES: tuple[tuple[Decimal, str, str], ...] = (
    (Decimal("3.0"), "II", "MI"),
    (Decimal("5.0"), "MI", "MM"),
    (Decimal("7.0"), "MM", "MS"),
    (Decimal("9.0"), "MS", "SS"),
)


def parse_decimal(raw: Any, default: Decimal = Decimal("0")) -> Decimal:
    """Converte texto numerico (virgula ou ponto) para Decimal exato sem erros IEEE-754."""
    if raw is None:
        return default
    text = str(raw).strip().replace("%", "").strip()
    if not text:
        return default
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        dec = Decimal(text)
        if dec.is_nan() or dec.is_infinite():
            return default
        return dec
    except InvalidOperation:
        return default


def detect_probable_0_100_scale(series: pd.Series) -> bool:
    """Detecta preventivamente se ha notas acima de 10 (indicando provavel escala 0-100)."""
    for raw in series:
        val = parse_decimal(raw, default=Decimal("0"))
        if val > Decimal("10"):
            return True
    return False


def convert_grade_scale(value: Decimal, scale_mode: ScaleMode) -> Decimal:
    """Converte qualquer nota para a escala canonica interna 0-10 usando Decimal."""
    if scale_mode in ("converter_0_100_para_0_10", "manter_0_100"):
        return value / Decimal("10")
    return value


def format_display_grade(grade_0_10: Decimal, scale_mode: ScaleMode) -> Decimal:
    """Retorna a nota na escala de exibicao desejada pelo usuario."""
    if scale_mode == "manter_0_100":
        return (grade_0_10 * Decimal("10")).quantize(Decimal("0.01"))
    return grade_0_10.quantize(Decimal("0.01"))


class GradingPolicy(Protocol):
    """Contrato Strategy para atribuir mencao a partir de nota (0-10) e frequencia (%)."""

    def evaluate_mention(self, grade_0_10: Decimal, frequency: Decimal) -> str: ...


class UnbGradingPolicy:
    """Escala oficial de mencoes da Universidade de Brasilia (UnB)."""

    def __init__(self, min_frequency: Decimal = Decimal("75.0")) -> None:
        self.min_frequency = min_frequency

    def evaluate_mention(self, grade_0_10: Decimal, frequency: Decimal) -> str:
        if frequency < self.min_frequency:
            return "SR"
        if grade_0_10 <= Decimal("0"):
            return "SR"
        if grade_0_10 >= Decimal("9.0"):
            return "SS"
        if grade_0_10 >= Decimal("7.0"):
            return "MS"
        if grade_0_10 >= Decimal("5.0"):
            return "MM"
        if grade_0_10 >= Decimal("3.0"):
            return "MI"
        return "II"


class RoundingPolicy(Protocol):
    """Contrato Strategy para politica condicional de arredondamento de notas."""

    def apply(
        self,
        grade_0_10: Decimal,
        frequency: Decimal,
        min_frequency: Decimal,
    ) -> tuple[Decimal, bool, str]: ...


class BoundaryRoundingPolicy:
    """Arredonda ate 'tolerance' decimos somente quando houver mudanca de mencao e freq >= minimo."""

    def __init__(
        self,
        tolerance: Decimal = Decimal("0.1"),
        boundaries: Sequence[tuple[Decimal, str, str]] = DEFAULT_UNB_BOUNDARIES,
    ) -> None:
        if tolerance < Decimal("0"):
            raise ValueError("A tolerancia de arredondamento nao pode ser negativa.")
        self.tolerance = tolerance
        self.boundaries = tuple(sorted(boundaries, key=lambda b: b[0]))

    def apply(
        self,
        grade_0_10: Decimal,
        frequency: Decimal,
        min_frequency: Decimal,
    ) -> tuple[Decimal, bool, str]:
        if self.tolerance == Decimal("0"):
            return grade_0_10, False, "Arredondamento desativado (tolerancia = 0)."
        if frequency < min_frequency:
            return (
                grade_0_10,
                False,
                f"Bloqueado: frequencia ({frequency}%) abaixo do minimo ({min_frequency}%).",
            )
        if grade_0_10 <= Decimal("0"):
            return grade_0_10, False, "Bloqueado: nota zero permanece SR."

        for limit, from_mention, to_mention in self.boundaries:
            gap = limit - grade_0_10
            if Decimal("0") < gap <= self.tolerance:
                return (
                    limit,
                    True,
                    f"Arredondamento de +{gap} para mudanca de mencao ({from_mention} -> {to_mention}).",
                )

        return grade_0_10, False, "Sem mudanca de mencao dentro da tolerancia."
