"""Modelos imutaveis para fechamento de notas e mencoes da Disciplina GDS (UnB)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal

import pandas as pd

ScaleMode = Literal["manter_0_10", "converter_0_100_para_0_10", "manter_0_100"]


@dataclass(frozen=True)
class ClosingOptions:
    """Parametros configuraveis para avaliacao de mencoes e arredondamento."""

    grade_column: str = "NotaFinal"
    frequency_column: str = "Frequencia (%)"
    mention_column: str = "Mencao"
    id_column: str = "matricula"
    name_column: str = "nome"
    scale_mode: ScaleMode = "manter_0_10"
    rounding_tolerance: Decimal = Decimal("0.1")
    min_frequency: Decimal = Decimal("75.0")


@dataclass(frozen=True)
class GradeEvaluation:
    """Resultado auditavel da avaliacao de um unico registro academico."""

    row_index: int
    student_id: str
    student_name: str
    frequency: Decimal
    original_grade: Decimal
    scaled_grade_0_10: Decimal
    final_grade_0_10: Decimal
    display_final_grade: Decimal
    previous_mention: str
    final_mention: str
    delta_0_10: Decimal
    rounded: bool
    reason: str


@dataclass(frozen=True)
class ClosingPreview:
    """Previa antes da exportacao, destacando quem mudaria de mencao."""

    evaluations: tuple[GradeEvaluation, ...]
    rounding_candidates: tuple[GradeEvaluation, ...]
    probable_0_100_detected: bool
    stats: dict[str, Any]


@dataclass(frozen=True)
class ClosingResult:
    """Planilha final pronta para envio + auditoria completa do fechamento."""

    final_df: pd.DataFrame
    audit_df: pd.DataFrame
    stats: dict[str, Any]
