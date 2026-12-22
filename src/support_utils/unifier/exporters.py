"""Exportacao estilizada dos resultados de unificacao (Excel/CSV/Ambos)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

from support_utils.core.io import CsvTabularWriter, SheetSpec, StyledExcelWriter

from .models import OutputFormat, UnificationResult


def export_unification_result(
    result: UnificationResult,
    output_dir: Path,
    output_format: OutputFormat = "xlsx",
    base_name: str = "Base_Consolidada_Valida",
) -> tuple[Path, ...]:
    """Salva os arquivos de saida preservando auditoria e formato texto em IDs."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    if output_format in ("csv", "ambos"):
        csv_valid = output_dir / f"{base_name}.csv"
        written.append(CsvTabularWriter().write([SheetSpec(title="Validos", df=result.valid_df)], csv_valid))
        if not result.invalid_df.empty:
            csv_inv = output_dir / "Inconformidades_Regras.csv"
            written.append(
                CsvTabularWriter().write([SheetSpec(title="Inconformidades", df=result.invalid_df)], csv_inv)
            )
        if not result.duplicates_df.empty:
            csv_dup = output_dir / "Duplicados_Removidos.csv"
            written.append(
                CsvTabularWriter().write([SheetSpec(title="Duplicados", df=result.duplicates_df)], csv_dup)
            )

    if output_format in ("xlsx", "ambos"):
        xlsx_path = output_dir / f"{base_name}.xlsx"
        resumo_rows = [
            ("Gerado em", datetime.now().strftime("%d/%m/%Y %H:%M:%S")),
            ("Arquivos lidos com sucesso", result.stats.get("arquivos_ok", 0)),
            ("Arquivos com erro", result.stats.get("arquivos_erro", 0)),
            ("Total de linhas consolidadas (bruto)", result.stats.get("total_bruto", 0)),
            ("Linhas validas na base final", len(result.valid_df)),
            ("Linhas com inconformidades", len(result.invalid_df)),
            ("Linhas duplicadas separadas", len(result.duplicates_df)),
        ]
        resumo_df = pd.DataFrame(resumo_rows, columns=["Indicador", "Valor"])

        reports_df = pd.DataFrame(
            [
                {
                    "ARQUIVO": r.filename,
                    "STATUS": r.status,
                    "LINHAS": r.rows,
                    "COLUNAS_FALTANTES": ", ".join(r.missing_columns),
                    "COLUNAS_EXTRAS": ", ".join(r.extra_columns),
                    "ERRO": r.error,
                }
                for r in result.file_reports
            ]
        )

        sheets = [
            SheetSpec(title="Resumo", df=resumo_df),
            SheetSpec(title="Base_Consolidada_Valida", df=result.valid_df),
        ]
        if not result.invalid_df.empty:
            sheets.append(
                SheetSpec(
                    title="Inconformidades_Regras",
                    df=result.invalid_df,
                    highlight_header_substrings={"MOTIVO_FALHA": "C00000"},
                )
            )
        if not result.duplicates_df.empty:
            sheets.append(SheetSpec(title="Duplicados_Removidos", df=result.duplicates_df))
        sheets.append(
            SheetSpec(
                title="Auditoria_Arquivos",
                df=reports_df,
                status_col="STATUS",
                status_fills={"OK": "E2EFDA", "VAZIO": "FFF2CC", "ERRO": "FCE4D6"},
            )
        )
        written.append(StyledExcelWriter().write(sheets, xlsx_path))

    return tuple(written)
