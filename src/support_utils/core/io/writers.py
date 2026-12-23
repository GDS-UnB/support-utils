"""Escritores tabulares estilizados e extensíveis (Strategy + Factory OCP)."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

import openpyxl
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

DEFAULT_TEXT_COLUMN_HINTS: frozenset[str] = frozenset(
    {
        "identificador_principal",
        "identificador_candidata",
        "ID_INATIVO",
        "usuario_id",
        "identificador_externo",
        "MATRÍCULA",
        "MATRICULA",
        "matricula",
        "CPF",
        "cpf",
        "chave",
    }
)

DEFAULT_FLOAT_COLUMN_HINTS: frozenset[str] = frozenset(
    {
        "CONFIANCA",
        "valor_prioridade_candidata",
        "nota_parcial_100",
        "nota_parcial_10",
        "NotaFinal",
        "nota_original",
        "nota_final",
    }
)


@dataclass(frozen=True)
class SheetSpec:
    """Especificacao visual de uma aba Excel estilizada."""

    title: str
    df: pd.DataFrame
    status_col: str | None = None
    status_fills: Mapping[str, str] = field(default_factory=dict)
    text_cols: frozenset[str] = DEFAULT_TEXT_COLUMN_HINTS
    float_cols: frozenset[str] = DEFAULT_FLOAT_COLUMN_HINTS
    highlight_header_substrings: Mapping[str, str] = field(default_factory=dict)


class TabularWriter(Protocol):
    """Contrato Strategy para exportacao de tabelas."""

    def write(self, sheets: Sequence[SheetSpec], output_path: Path, **options: Any) -> Path: ...


class CsvTabularWriter:
    """Exporta uma tabela em CSV UTF-8 com BOM (abre acentos corretamente no Excel PT-BR)."""

    def write(self, sheets: Sequence[SheetSpec], output_path: Path, **options: Any) -> Path:
        if not sheets:
            raise ValueError("Nenhuma tabela fornecida para exportacao CSV.")
        path = Path(output_path)
        if path.suffix.lower() != ".csv":
            path = path.with_suffix(".csv")
        path.parent.mkdir(parents=True, exist_ok=True)
        sep: str = options.get("sep", ",")
        try:
            sheets[0].df.to_csv(path, index=False, encoding="utf-8-sig", sep=sep)
        except PermissionError as exc:
            raise PermissionError(
                f"O arquivo '{path}' esta aberto em outro programa (ex: Excel). "
                "Feche o arquivo e tente novamente."
            ) from exc
        return path


class StyledExcelWriter:
    """Exportador padrao Excel (.xlsx) com cabecalho padronizado, filtros e largura automatica."""

    HEADER_COLOR = "1F4E78"

    @classmethod
    def _write_header_row(
        cls,
        ws: Worksheet,
        headers: Sequence[str],
        header_fill: PatternFill,
        header_font: Font,
        header_highlight_cache: Mapping[str, PatternFill],
    ) -> None:
        ws.append(list(headers))
        for col_idx, col_name in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = next(
                (h_fill for substr, h_fill in header_highlight_cache.items() if substr in col_name),
                header_fill,
            )
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    @classmethod
    def _write_data_row(
        cls,
        ws: Worksheet,
        row_idx: int,
        headers: Sequence[str],
        record: Mapping[str, Any],
        spec: SheetSpec,
        fill_cache: Mapping[str, PatternFill],
    ) -> None:
        row_fill = (
            fill_cache.get(str(record[spec.status_col]))
            if spec.status_col and spec.status_col in record
            else None
        )
        for col_idx, col_name in enumerate(headers, start=1):
            val = record[col_name]
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            if col_name in spec.text_cols and val is not None:
                cell.value = str(val)
                cell.number_format = "@"
            elif col_name in spec.float_cols and isinstance(val, (int, float)):
                cell.number_format = "0.00"
            if row_fill is not None:
                cell.fill = row_fill
            cell.alignment = Alignment(vertical="center")

    @staticmethod
    def _auto_fit_columns(ws: Worksheet, headers: Sequence[str], row_count: int) -> None:
        sample_end = min(row_count + 2, 200)
        for col_idx, col_name in enumerate(headers, start=1):
            max_len = len(str(col_name))
            for row_idx in range(2, sample_end):
                val = ws.cell(row=row_idx, column=col_idx).value
                if val is not None:
                    max_len = max(max_len, len(str(val)))
            ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 4, 12), 55)

    @classmethod
    def style_worksheet(cls, ws: Worksheet, spec: SheetSpec) -> None:
        header_fill = PatternFill(start_color=cls.HEADER_COLOR, end_color=cls.HEADER_COLOR, fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        fill_cache = {
            status: PatternFill(start_color=color, end_color=color, fill_type="solid")
            for status, color in spec.status_fills.items()
        }
        header_highlight_cache = {
            substr: PatternFill(start_color=color, end_color=color, fill_type="solid")
            for substr, color in spec.highlight_header_substrings.items()
        }

        df = spec.df
        headers = [str(c) for c in df.columns]
        if not headers:
            ws.append(["Nenhum registro nesta categoria."])
            ws["A1"].font = Font(italic=True, color="595959")
            ws.column_dimensions["A"].width = 45
            return

        cls._write_header_row(ws, headers, header_fill, header_font, header_highlight_cache)
        records = df.to_dict("records")
        for row_idx, record in enumerate(records, start=2):
            cls._write_data_row(ws, row_idx, headers, record, spec, fill_cache)

        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(records) + 1}"
        cls._auto_fit_columns(ws, headers, len(records))

    def write(self, sheets: Sequence[SheetSpec], output_path: Path, **options: Any) -> Path:
        if not sheets:
            raise ValueError("Nenhuma aba fornecida para exportacao Excel.")
        path = Path(output_path)
        if path.suffix.lower() != ".xlsx":
            path = path.with_suffix(".xlsx")
        path.parent.mkdir(parents=True, exist_ok=True)

        wb = openpyxl.Workbook()
        first_ws = wb.active
        if first_ws is None:
            raise RuntimeError("Workbook sem planilha ativa.")
        first_ws.title = _sanitize_sheet_title(sheets[0].title)
        self.style_worksheet(first_ws, sheets[0])

        for spec in sheets[1:]:
            ws = wb.create_sheet(title=_sanitize_sheet_title(spec.title))
            self.style_worksheet(ws, spec)

        try:
            wb.save(path)
        except PermissionError as exc:
            raise PermissionError(
                f"O arquivo '{path}' esta aberto no Excel. Feche a planilha e tente novamente."
            ) from exc
        return path


class JsonWriter:
    """Exportador estruturado JSON UTF-8."""

    def write(self, sheets: Sequence[SheetSpec], output_path: Path, **options: Any) -> Path:
        path = Path(output_path)
        if path.suffix.lower() != ".json":
            path = path.with_suffix(".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        payload: dict[str, Any] = {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "sheets": {spec.title: spec.df.to_dict(orient="records") for spec in sheets},
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        return path


class TabularWriterFactory:
    """Fabrica extensivel de escritores indexada por extensao (OCP)."""

    def __init__(self) -> None:
        self._writers: dict[str, TabularWriter] = {}

    def register(self, extension: str, writer: TabularWriter) -> None:
        ext = extension.strip().lower()
        if not ext.startswith("."):
            ext = f".{ext}"
        self._writers[ext] = writer

    def get_writer(self, output_path: Path) -> TabularWriter:
        suffix = output_path.suffix.lower() or ".xlsx"
        writer = self._writers.get(suffix)
        if writer is None:
            supported = ", ".join(sorted(self._writers.keys()))
            raise ValueError(
                f"Formato de saida nao suportado para '{output_path.name}'. Formatos aceitos: {supported}."
            )
        return writer

    def write(self, sheets: Sequence[SheetSpec], output_path: Path, **options: Any) -> Path:
        return self.get_writer(output_path).write(sheets, output_path, **options)

    @classmethod
    def create_default(cls) -> TabularWriterFactory:
        factory = cls()
        factory.register(".xlsx", StyledExcelWriter())
        factory.register(".csv", CsvTabularWriter())
        factory.register(".json", JsonWriter())
        return factory


def _sanitize_sheet_title(title: str) -> str:
    """Garante nome de aba valido no Excel (<= 31 caracteres, sem caracteres proibidos)."""
    cleaned = title
    for ch in ("\\", "/", "*", "?", ":", "[", "]"):
        cleaned = cleaned.replace(ch, "_")
    return (cleaned.strip() or "Planilha")[:31]
