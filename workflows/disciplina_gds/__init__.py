"""Recursos independentes e politica de fechamento de notas da Disciplina GDS (UnB)."""

from .facade import DisciplinaClosingFacade
from .grading import (
    BoundaryRoundingPolicy,
    GradingPolicy,
    RoundingPolicy,
    UnbGradingPolicy,
    convert_grade_scale,
    detect_probable_0_100_scale,
    parse_decimal,
)
from .models import (
    ClosingOptions,
    ClosingPreview,
    ClosingResult,
    GradeEvaluation,
    ScaleMode,
)
from .presets import (
    get_gds_eventos_unification_preset,
    get_gds_pdf_preset,
    get_gds_sr_reconciliation_preset,
)

__all__ = [
    "BoundaryRoundingPolicy",
    "ClosingOptions",
    "ClosingResult",
    "ClosingPreview",
    "DisciplinaClosingFacade",
    "GradeEvaluation",
    "GradingPolicy",
    "RoundingPolicy",
    "ScaleMode",
    "UnbGradingPolicy",
    "convert_grade_scale",
    "detect_probable_0_100_scale",
    "get_gds_eventos_unification_preset",
    "get_gds_pdf_preset",
    "get_gds_sr_reconciliation_preset",
    "parse_decimal",
]
