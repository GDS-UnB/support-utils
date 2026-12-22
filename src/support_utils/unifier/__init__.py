"""Pacote modular para unificacao (UNION vertical) e validacao de bases CSV/XLSX."""

from .deduplicator import DeduplicationStrategy, KeyDeduplication, NoDeduplication
from .engine import ProgressCallback, UnificationEngine
from .exporters import export_unification_result
from .models import (
    FileReadReport,
    OutputFormat,
    PositionalUnionPlan,
    UnificationOptions,
    UnificationResult,
    ValidationRuleSpec,
)
from .schema import ColumnMapper, apply_positional_union, suggest_positional_union
from .validators import (
    AllowedValuesValidator,
    FieldValidator,
    PresetValidator,
    RegexFullMatchValidator,
    ValidatorRegistry,
    create_default_validator_registry,
    get_preset_labels,
)

__all__ = [
    "AllowedValuesValidator",
    "ColumnMapper",
    "DeduplicationStrategy",
    "FieldValidator",
    "FileReadReport",
    "KeyDeduplication",
    "NoDeduplication",
    "OutputFormat",
    "PositionalUnionPlan",
    "PresetValidator",
    "ProgressCallback",
    "RegexFullMatchValidator",
    "UnificationEngine",
    "UnificationOptions",
    "UnificationResult",
    "ValidationRuleSpec",
    "ValidatorRegistry",
    "apply_positional_union",
    "create_default_validator_registry",
    "export_unification_result",
    "get_preset_labels",
    "suggest_positional_union",
]
