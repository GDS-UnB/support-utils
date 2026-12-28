"""Pacote modular para unificacao (UNION vertical) e validacao de bases CSV/XLSX."""

from .aligner import (
    ColumnAligner,
    ColumnProfile,
    HybridSchemaAligner,
    data_profile_similarity,
    extract_column_profile,
    hungarian_max_assignment,
    lexical_header_similarity,
    load_aliases_from_json,
)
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
    build_unique_file_labels,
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
    "ColumnAligner",
    "ColumnMapper",
    "ColumnProfile",
    "DeduplicationStrategy",
    "FieldValidator",
    "FileReadReport",
    "HybridSchemaAligner",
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
    "build_unique_file_labels",
    "create_default_validator_registry",
    "data_profile_similarity",
    "export_unification_result",
    "extract_column_profile",
    "get_preset_labels",
    "hungarian_max_assignment",
    "lexical_header_similarity",
    "load_aliases_from_json",
    "suggest_positional_union",
]
