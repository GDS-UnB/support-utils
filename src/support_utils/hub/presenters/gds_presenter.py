"""Presenter MVP para os recursos independentes da Disciplina GDS (UnB)."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from pathlib import Path
from typing import Literal

import pandas as pd

from support_utils.core.io import TabularReaderFactory
from support_utils.workflows.disciplina_gds import (
    ClosingOptions,
    ClosingPreview,
    ClosingResult,
    DisciplinaClosingFacade,
    ScaleMode,
    parse_decimal,
)


class GdsPresenter:
    """Gerencia deteccao preventiva de escala 0-100, previa e exportacao do fechamento."""

    def __init__(self, facade: DisciplinaClosingFacade | None = None) -> None:
        self._reader = TabularReaderFactory.create_default()
        self._facade = facade or DisciplinaClosingFacade()
        self.df: pd.DataFrame = pd.DataFrame()
        self.file_path: Path | None = None

    def load_file(self, path: Path) -> list[str]:
        self.file_path = Path(path)
        self.df = self._reader.read(self.file_path)
        return [str(c) for c in self.df.columns]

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
