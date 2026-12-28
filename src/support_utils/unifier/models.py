"""Modelos de dominio imutaveis para unificacao (UNION vertical) e validacao."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import pandas as pd

ReadErrorPolicy = Literal["interromper", "registrar_e_continuar"]
DeduplicationMode = Literal["nenhuma", "manter_primeiro", "manter_ultimo"]
OutputFormat = Literal["xlsx", "csv", "ambos"]


def build_unique_file_labels(paths: Sequence[Path]) -> dict[Path, str]:
    """Gera rotulos unicos por arquivo, desambiguando homonimos com a pasta pai."""
    resolved_paths = [Path(p) for p in paths]
    name_counts: dict[str, int] = {}
    for p in resolved_paths:
        name_counts[p.name] = name_counts.get(p.name, 0) + 1

    labels: dict[Path, str] = {}
    used_counts: dict[str, int] = {}
    for p in resolved_paths:
        base_label = f"{p.parent.name}/{p.name}" if name_counts[p.name] > 1 and p.parent.name else p.name
        occ = used_counts.get(base_label, 0) + 1
        used_counts[base_label] = occ
        labels[p] = base_label if occ == 1 else f"{base_label} #{occ}"
    return labels


@dataclass(frozen=True)
class PositionalUnionPlan:
    """Plano de UNION posicional (estilo PowerBI): alinha colunas pela ordem escolhida.

    Exemplo:
        final_columns = ("NOME", "MATRICULA")
        file_bindings = {
            "evento_1.csv": ("NOME", "matrícula"),
            "evento_2.csv": ("nome completo", "matricula"),
            "evento_3.csv": ("Nome Completo", None),  # None preenche em branco
        }
    """

    final_columns: tuple[str, ...]
    file_bindings: dict[str, tuple[str | None, ...]]

    def validate(self) -> None:
        if not self.final_columns:
            raise ValueError("Defina pelo menos uma coluna final para realizar o UNION.")
        cleaned = [col.strip() for col in self.final_columns]
        if any(not col for col in cleaned):
            raise ValueError("Nenhum nome de coluna final pode ficar vazio.")
        normalized = [col.upper() for col in cleaned]
        if len(set(normalized)) != len(normalized):
            duplicates = sorted({col for col in cleaned if normalized.count(col.upper()) > 1})
            raise ValueError(
                f"Existem nomes de coluna final duplicados: {', '.join(duplicates)}. "
                "Cada coluna final deve ter um nome unico."
            )
        expected_len = len(self.final_columns)
        for fname, cols in self.file_bindings.items():
            if len(cols) != expected_len:
                raise ValueError(
                    f"O arquivo '{fname}' possui {len(cols)} coluna(s) mapeada(s), "
                    f"mas o plano exige {expected_len} posicao(oes)."
                )

    def to_dict(self) -> dict[str, Any]:
        return {
            "final_columns": list(self.final_columns),
            "file_bindings": {k: list(v) for k, v in self.file_bindings.items()},
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> PositionalUnionPlan:
        final_cols = tuple(str(c) for c in raw.get("final_columns", ()))
        bindings = {
            str(k): tuple((None if c is None or str(c) == "" else str(c)) for c in v)
            for k, v in raw.get("file_bindings", {}).items()
        }
        plan = cls(final_columns=final_cols, file_bindings=bindings)
        plan.validate()
        return plan


@dataclass(frozen=True)
class ValidationRuleSpec:
    """Especificacao declarativa de regra de validacao de coluna."""

    column: str = ""
    column_keywords: tuple[str, ...] = ()
    preset: str = ""
    regex: str = ""
    allowed_values: tuple[str, ...] = ()
    error_message: str = "Valor fora do padrao esperado."

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ValidationRuleSpec:
        return cls(
            column=str(raw.get("column", "")).strip(),
            column_keywords=tuple(str(k).strip() for k in raw.get("column_keywords", ())),
            preset=str(raw.get("preset", "")).strip(),
            regex=str(raw.get("regex", "")).strip(),
            allowed_values=tuple(str(v) for v in raw.get("allowed_values", ())),
            error_message=str(raw.get("error_message", "Valor fora do padrao esperado.")).strip(),
        )


@dataclass(frozen=True)
class FileReadReport:
    """Auditoria individual de leitura de cada arquivo do lote."""

    filename: str
    rows: int
    status: str  # "OK" | "VAZIO" | "ERRO"
    columns_found: tuple[str, ...] = ()
    missing_columns: tuple[str, ...] = ()
    extra_columns: tuple[str, ...] = ()
    error: str = ""


@dataclass(frozen=True)
class UnificationOptions:
    """Opcoes de execucao do motor de unificacao."""

    include_origin: bool = True
    output_format: OutputFormat = "xlsx"
    read_error_policy: ReadErrorPolicy = "interromper"
    column_mapping: dict[str, tuple[str, ...]] = field(default_factory=dict)
    positional_plan: PositionalUnionPlan | None = None
    validations: tuple[ValidationRuleSpec, ...] = ()
    deduplication_mode: DeduplicationMode = "nenhuma"
    deduplication_keys: tuple[str, ...] = ()
    excel_engine: str = "openpyxl"
    sheet_name: str | int = 0


@dataclass(frozen=True)
class UnificationResult:
    """Saida consolidada da unificacao com auditoria completa."""

    valid_df: pd.DataFrame
    invalid_df: pd.DataFrame
    duplicates_df: pd.DataFrame
    file_reports: tuple[FileReadReport, ...]
    stats: dict[str, Any]
