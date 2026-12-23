"""Exportacao de resultados de conversao PDF para CSV UTF-8 BOM e Excel estilizado."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from support_utils.core.io import CsvTabularWriter, SheetSpec, StyledExcelWriter

from .models import OutputFormat


def export_conversion_result(
    headers: list[str],
    data_rows: list[list[str]],
    output_dir: Path,
    base_name: str,
    output_format: OutputFormat,
    total_pages: int,
    pages_without_tables: tuple[int, ...],
    warnings: tuple[str, ...],
) -> tuple[Path, ...]:
    """Grava os arquivos de saida solicitados (csv, xlsx ou ambos) usando support_core."""
    output_dir.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(data_rows, columns=headers) if headers else pd.DataFrame()
    written: list[Path] = []

    if output_format in ("csv", "ambos"):
        csv_path = output_dir / f"{base_name}_unificado.csv"
        written.append(CsvTabularWriter().write([SheetSpec(title="Dados", df=df)], csv_path))

    if output_format in ("xlsx", "ambos"):
        xlsx_path = output_dir / f"{base_name}_unificado.xlsx"
        resumo_df = pd.DataFrame(
            [
                ("Arquivo base", base_name),
                ("Total de paginas", total_pages),
                ("Total de linhas de dados", len(data_rows)),
                ("Total de colunas", len(headers)),
                (
                    "Paginas sem tabelas",
                    ", ".join(str(p) for p in pages_without_tables) if pages_without_tables else "Nenhuma",
                ),
                ("Avisos", " | ".join(warnings) if warnings else "Nenhum"),
            ],
            columns=["Indicador", "Valor"],
        )
        sheets = [
            SheetSpec(title="Resumo", df=resumo_df),
            SheetSpec(title="Dados_Extraidos", df=df),
        ]
        written.append(StyledExcelWriter().write(sheets, xlsx_path))

    return tuple(written)
