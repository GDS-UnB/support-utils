"""Fachada autonoma para fechamento de notas, conversao de escala e arredondamento (GDS/UnB)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

import pandas as pd

from support_utils.core.io import CsvTabularWriter, SheetSpec, StyledExcelWriter
from support_utils.core.text import normalize_col_label

from .grading import (
    BoundaryRoundingPolicy,
    GradingPolicy,
    RoundingPolicy,
    UnbGradingPolicy,
    convert_grade_scale,
    detect_probable_0_100_scale,
    format_display_grade,
    parse_decimal,
)
from .models import ClosingOptions, ClosingPreview, ClosingResult, GradeEvaluation


def _find_col(df: pd.DataFrame, desired: str, required: bool = True) -> str | None:
    norm_map = {normalize_col_label(c): str(c) for c in df.columns}
    actual = norm_map.get(normalize_col_label(desired))
    if actual is None and required:
        raise KeyError(
            f"Coluna '{desired}' nao encontrada na planilha. Colunas disponiveis: {list(df.columns)}"
        )
    return actual


class DisciplinaClosingFacade:
    """Aplica escala (0-10 / 0-100), mencoes UnB e arredondamento condicional de forma independente."""

    def __init__(
        self,
        grading_policy: GradingPolicy | None = None,
        rounding_policy: RoundingPolicy | None = None,
    ) -> None:
        self._grading_policy = grading_policy
        self._rounding_policy = rounding_policy

    @staticmethod
    def _evaluate_row(
        idx: int,
        row: pd.Series,
        cols: tuple[str, str | None, str | None, str | None, str | None],
        options: ClosingOptions,
        grading: GradingPolicy,
        rounding: RoundingPolicy,
    ) -> GradeEvaluation:
        grade_col, freq_col, mention_col, id_col, name_col = cols
        orig_grade = parse_decimal(row[grade_col], default=Decimal("0"))
        freq = (
            parse_decimal(row[freq_col], default=Decimal("100")) if freq_col is not None else Decimal("100")
        )
        scaled_0_10 = convert_grade_scale(orig_grade, options.scale_mode)
        raw_mention = str(row[mention_col]).strip().upper() if mention_col is not None else ""
        prev_mention = raw_mention or grading.evaluate_mention(scaled_0_10, freq)
        final_0_10, rounded, reason = rounding.apply(scaled_0_10, freq, options.min_frequency)
        final_mention = grading.evaluate_mention(final_0_10, freq)
        return GradeEvaluation(
            row_index=idx,
            student_id=str(row[id_col]).strip() if id_col is not None else "",
            student_name=str(row[name_col]).strip() if name_col is not None else "",
            frequency=freq,
            original_grade=orig_grade,
            scaled_grade_0_10=scaled_0_10,
            final_grade_0_10=final_0_10,
            display_final_grade=format_display_grade(final_0_10, options.scale_mode),
            previous_mention=prev_mention,
            final_mention=final_mention,
            delta_0_10=final_0_10 - scaled_0_10,
            rounded=rounded,
            reason=reason,
        )

    def preview_closing(self, df: pd.DataFrame, options: ClosingOptions) -> ClosingPreview:
        """Avalia todos os registros sem modificar a planilha, destacando candidatos ao arredondamento."""
        grade_col = _find_col(df, options.grade_column, required=True)
        if grade_col is None:
            raise KeyError(f"Coluna '{options.grade_column}' nao encontrada na planilha.")
        cols = (
            grade_col,
            _find_col(df, options.frequency_column, required=False),
            _find_col(df, options.mention_column, required=False),
            _find_col(df, options.id_column, required=False),
            _find_col(df, options.name_column, required=False),
        )
        grading = self._grading_policy or UnbGradingPolicy(min_frequency=options.min_frequency)
        rounding = self._rounding_policy or BoundaryRoundingPolicy(tolerance=options.rounding_tolerance)
        probable_100 = detect_probable_0_100_scale(df[grade_col])

        evaluations = [
            self._evaluate_row(idx, df.iloc[idx], cols, options, grading, rounding) for idx in range(len(df))
        ]
        candidates = [ev for ev in evaluations if ev.rounded]
        stats = {
            "total_registros": len(evaluations),
            "elegiveis_arredondamento": len(candidates),
            "escala_0_100_detectada": probable_100,
            "scale_mode": options.scale_mode,
            "tolerancia": str(options.rounding_tolerance),
            "frequencia_minima": str(options.min_frequency),
        }
        return ClosingPreview(
            evaluations=tuple(evaluations),
            rounding_candidates=tuple(candidates),
            probable_0_100_detected=probable_100,
            stats=stats,
        )

    @staticmethod
    def _resolve_applied_action(
        ev: GradeEvaluation,
        excluded: set[int],
        options: ClosingOptions,
        grading: GradingPolicy,
    ) -> tuple[Decimal, str, str, str]:
        if ev.row_index in excluded and ev.rounded:
            new_grade = ev.scaled_grade_0_10
            return (
                format_display_grade(new_grade, options.scale_mode),
                grading.evaluate_mention(new_grade, ev.frequency),
                "ARREDONDAMENTO_DESMARCADO",
                "Desmarcado manualmente na previa.",
            )
        if ev.rounded:
            return ev.display_final_grade, ev.final_mention, "ARREDONDAMENTO_MENCAO", ev.reason
        if options.scale_mode == "converter_0_100_para_0_10" and ev.original_grade > 0:
            return (
                ev.display_final_grade,
                ev.final_mention,
                "CONVERSAO_ESCALA",
                "Nota convertida da escala 0-100 para 0-10.",
            )
        if ev.final_mention != ev.previous_mention:
            return (
                ev.display_final_grade,
                ev.final_mention,
                "RECALCULO_MENCAO",
                "Mencao recalculada pela escala oficial UnB.",
            )
        return ev.display_final_grade, ev.final_mention, "", ""

    def apply_closing(
        self,
        df: pd.DataFrame,
        options: ClosingOptions,
        excluded_row_indices: Iterable[int] = (),
    ) -> ClosingResult:
        """Gera a planilha final aplicando escala, mencoes e arredondamentos aprovados."""
        preview = self.preview_closing(df, options)
        excluded = set(excluded_row_indices)
        grading = self._grading_policy or UnbGradingPolicy(min_frequency=options.min_frequency)

        grade_col = _find_col(df, options.grade_column, required=True)
        if grade_col is None:
            raise KeyError(f"Coluna '{options.grade_column}' nao encontrada na planilha.")
        mention_col = _find_col(df, options.mention_column, required=False) or options.mention_column

        final_df = df.copy()
        if mention_col not in final_df.columns:
            final_df[mention_col] = ""

        grade_pos = int(final_df.columns.get_loc(grade_col))
        mention_pos = int(final_df.columns.get_loc(mention_col))
        audit_rows: list[dict[str, str | int]] = []
        timestamp = datetime.now().isoformat(timespec="seconds")
        applied_roundings = 0
        scale_converted = 0

        for ev in preview.evaluations:
            disp, new_mention, action, reason = self._resolve_applied_action(ev, excluded, options, grading)
            final_df.iat[ev.row_index, grade_pos] = f"{disp:.2f}"
            final_df.iat[ev.row_index, mention_pos] = new_mention
            if action == "ARREDONDAMENTO_MENCAO":
                applied_roundings += 1
            elif action == "CONVERSAO_ESCALA":
                scale_converted += 1
            if action:
                audit_rows.append(
                    {
                        "linha": ev.row_index + 2,
                        "matricula": ev.student_id,
                        "nome": ev.student_name,
                        "frequencia": f"{ev.frequency}",
                        "nota_original": f"{ev.original_grade}",
                        "nota_final": f"{disp:.2f}",
                        "mencao_anterior": ev.previous_mention,
                        "mencao_final": new_mention,
                        "acao": action,
                        "motivo": reason,
                        "timestamp": timestamp,
                    }
                )

        stats = {
            **preview.stats,
            "arredondamentos_aplicados": applied_roundings,
            "arredondamentos_desmarcados": len(excluded & {c.row_index for c in preview.rounding_candidates}),
            "notas_convertidas_escala": scale_converted,
            "total_auditoria": len(audit_rows),
        }
        return ClosingResult(final_df=final_df, audit_df=pd.DataFrame(audit_rows), stats=stats)

    @staticmethod
    def export_closing(
        result: ClosingResult,
        output_path: Path,
        output_format: Literal["xlsx", "csv"] = "xlsx",
    ) -> Path:
        """Exporta planilha final de fechamento + aba Auditoria_Fechamento."""
        path = Path(output_path)
        if output_format == "csv":
            csv_path = CsvTabularWriter().write(
                [SheetSpec(title="Notas_Finais", df=result.final_df)],
                path.with_suffix(".csv"),
            )
            audit_path = path.with_name(f"{path.stem}_Auditoria.xlsx")
            StyledExcelWriter().write(
                [SheetSpec(title="Auditoria_Fechamento", df=result.audit_df)],
                audit_path,
            )
            return csv_path

        resumo_df = pd.DataFrame(
            [
                ("Total de registros", result.stats.get("total_registros", 0)),
                ("Modo de escala", result.stats.get("scale_mode", "")),
                ("Tolerancia de arredondamento", result.stats.get("tolerancia", "")),
                ("Frequencia minima (%)", result.stats.get("frequencia_minima", "")),
                ("Arredondamentos aplicados", result.stats.get("arredondamentos_aplicados", 0)),
                ("Arredondamentos desmarcados", result.stats.get("arredondamentos_desmarcados", 0)),
                ("Registros na auditoria", result.stats.get("total_auditoria", 0)),
            ],
            columns=["Indicador", "Valor"],
        )
        sheets = [
            SheetSpec(title="Resumo", df=resumo_df),
            SheetSpec(title="Notas_Finais", df=result.final_df),
            SheetSpec(
                title="Auditoria_Fechamento",
                df=result.audit_df,
                status_col="acao",
                status_fills={
                    "ARREDONDAMENTO_MENCAO": "E2EFDA",
                    "CONVERSAO_ESCALA": "DDEBF7",
                    "ARREDONDAMENTO_DESMARCADO": "FFF2CC",
                },
            ),
        ]
        return StyledExcelWriter().write(sheets, path.with_suffix(".xlsx"))
