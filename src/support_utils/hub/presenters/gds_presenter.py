"""Presenter MVP para os recursos independentes da Disciplina GDS (UnB)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Literal

import pandas as pd

from support_utils.core.io import TabularReaderFactory
from support_utils.unifier.aligner import lexical_header_similarity
from support_utils.workflows.disciplina_gds import (
    ClosingOptions,
    ClosingPreview,
    ClosingResult,
    DisciplinaClosingFacade,
    ScaleMode,
    parse_decimal,
)

_COLUMN_CANDIDATES: dict[str, tuple[str, ...]] = {
    "grade": ("NotaFinal", "Nota Final", "Nota", "Media Final", "Media"),
    "frequency": ("Frequencia (%)", "Frequencia", "Freq.", "Presenca"),
    "mention": ("Mencao", "Mencao Final", "Conceito"),
    "id": ("matricula", "mat.", "ra", "identificador"),
    "name": ("nome", "nome completo", "aluno", "estudante"),
}


def detect_gds_columns(columns: Sequence[str], min_score: float = 0.65) -> dict[str, str]:
    """Detecta automaticamente colunas de nota, frequência, menção, ID e nome."""
    detected: dict[str, str] = {}
    used: set[str] = set()
    for field, targets in _COLUMN_CANDIDATES.items():
        best_col = ""
        best_score = 0.0
        for col in columns:
            if col in used:
                continue
            score = max((lexical_header_similarity(col, tgt) for tgt in targets), default=0.0)
            if score > best_score:
                best_score = score
                best_col = col
        if best_col and best_score >= min_score:
            detected[field] = best_col
            used.add(best_col)
    return detected


def count_blocked_by_frequency(preview: ClosingPreview, min_frequency: Decimal) -> int:
    """Conta alunos com nota positiva bloqueados de arredondamento por frequência baixa."""
    zero = Decimal("0")
    return sum(
        1 for ev in preview.evaluations if ev.frequency < min_frequency and ev.scaled_grade_0_10 > zero
    )


class GdsPresenter:
    """Gerencia detecção preventiva de escala 0–100, prévia e exportação do fechamento."""

    def __init__(self, facade: DisciplinaClosingFacade | None = None) -> None:
        self._reader = TabularReaderFactory.create_default()
        self._facade = facade or DisciplinaClosingFacade()
        self.df: pd.DataFrame = pd.DataFrame()
        self.file_path: Path | None = None

    def load_file(self, path: Path, sheet_name: str | int | None = None) -> list[str]:
        self.file_path = Path(path)
        target_sheet = sheet_name
        if target_sheet is None and self.file_path.suffix.lower() in (".xlsx", ".xlsm"):
            import openpyxl

            wb = openpyxl.load_workbook(self.file_path, read_only=True)
            try:
                if "Base_Corrigida" in wb.sheetnames:
                    target_sheet = "Base_Corrigida"
            finally:
                wb.close()
        if target_sheet is not None:
            self.df = self._reader.read(self.file_path, sheet_name=target_sheet)
        else:
            self.df = self._reader.read(self.file_path)
        return [str(c) for c in self.df.columns]

    def validate_before_export(self, grade_column: str) -> str | None:
        if self.df.empty or self.file_path is None:
            return "Selecione uma planilha de notas (.csv ou .xlsx) para continuar."
        if not grade_column.strip():
            return "Escolha a coluna de nota antes de gerar a planilha final."
        return None

    def preview(
        self,
        grade_column: str,
        frequency_column: str = "Frequencia (%)",
        mention_column: str = "Mencao",
        id_column: str = "matricula",
        name_column: str = "nome",
        scale_mode: ScaleMode = "manter_0_10",
        tolerance_str: str = "0.1",
        min_frequency_str: str = "75.0",
    ) -> ClosingPreview:
        if self.df.empty:
            raise ValueError("Carregue primeiro uma planilha de notas (.csv ou .xlsx).")
        opts = ClosingOptions(
            grade_column=grade_column,
            frequency_column=frequency_column,
            mention_column=mention_column,
            id_column=id_column,
            name_column=name_column,
            scale_mode=scale_mode,
            rounding_tolerance=parse_decimal(tolerance_str, default=Decimal("0.1")),
            min_frequency=parse_decimal(min_frequency_str, default=Decimal("75.0")),
        )
        return self._facade.preview_closing(self.df, opts)

    def apply_and_export(
        self,
        options: ClosingOptions,
        output_path: Path,
        excluded_row_indices: Iterable[int] = (),
        output_format: Literal["xlsx", "csv"] = "xlsx",
    ) -> tuple[ClosingResult, Path]:
        if self.df.empty:
            raise ValueError("Carregue primeiro uma planilha de notas (.csv ou .xlsx).")
        result = self._facade.apply_closing(self.df, options, excluded_row_indices=excluded_row_indices)
        saved = self._facade.export_closing(result, output_path, output_format=output_format)
        return result, saved
