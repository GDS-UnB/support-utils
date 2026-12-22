"""Exportadores de relatório extensíveis (Strategy + Factory OCP)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Protocol

import openpyxl
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import ReconciliationResult


class ReportExporter(Protocol):
    """Contrato Strategy/ISP para exportação de resultados de reconciliação."""

    def export(self, result: ReconciliationResult, output_path: Path) -> Path: ...


class ExcelReportExporter:
    """Exportador padrão para planilha Excel (.xlsx) estilizada com 5 abas auditáveis."""

    @staticmethod
    def _style_worksheet(
        ws: openpyxl.worksheet.worksheet.Worksheet,
        df: pd.DataFrame,
        status_col: str | None = None,
    ) -> None:
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        recovered_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
        same_id_fill = PatternFill(start_color="DDEBF7", end_color="DDEBF7", fill_type="solid")
        review_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
        decision_header_fill = PatternFill(start_color="BF9000", end_color="BF9000", fill_type="solid")

        headers = list(df.columns)
        text_cols = {
            "identificador_principal",
            "identificador_candidata",
            "ID_INATIVO",
            "usuario_id",
            "identificador_externo",
            "MATRÍCULA",
            "MATRICULA",
        }
        float_cols = {"CONFIANCA", "valor_prioridade_candidata", "nota_parcial_100", "nota_parcial_10"}

        if not headers:
            ws.append(["Nenhum registro nesta categoria."])
            ws["A1"].font = Font(italic=True, color="595959")
            ws.column_dimensions["A"].width = 45
            return

        ws.append(headers)
        for col_idx, col_name in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = decision_header_fill if "DECISAO_EQUIPE" in col_name else header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        for row_idx, record in enumerate(df.to_dict("records"), start=2):
            row_fill = None
            if status_col and status_col in record:
                val = record[status_col]
                if val == "IDENTIFICADOR_DIVERGENTE_RECUPERADO":
                    row_fill = recovered_fill
                elif val == "IDENTIFICADOR_JA_CORRETO":
                    row_fill = same_id_fill
                elif val == "REVISAO_MANUAL":
                    row_fill = review_fill

            for col_idx, col_name in enumerate(headers, start=1):
                val = record[col_name]
                cell = ws.cell(row=row_idx, column=col_idx, value=val)
                if col_name in text_cols and val is not None:
                    cell.value = str(val)
                    cell.number_format = "@"
                elif col_name in float_cols and isinstance(val, (int, float)):
                    cell.number_format = "0.00"
                if row_fill is not None:
                    cell.fill = row_fill
                cell.alignment = Alignment(vertical="center")

        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(df) + 1}"

        for col_idx, col_name in enumerate(headers, start=1):
            max_len = len(str(col_name))
            for row_idx in range(2, min(len(df) + 2, 200)):
                val = ws.cell(row=row_idx, column=col_idx).value
                if val is not None:
                    max_len = max(max_len, len(str(val)))
            ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 4, 12), 55)

    def export(self, result: ReconciliationResult, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        wb = openpyxl.Workbook()
        stats = result.stats

        ws_resumo = wb.active
        ws_resumo.title = "Resumo"
        ws_resumo.append([result.report_title])
        ws_resumo["A1"].font = Font(size=14, bold=True, color="1F4E78")
        ws_resumo.append(["Gerado em:", datetime.now().strftime("%d/%m/%Y %H:%M:%S")])
        ws_resumo.append([])

        rows_summary = [
            (
                f"Total de registros analisados ({stats['nome_base_principal']})",
                stats["total_base_principal"],
            ),
            ("Linhas completamente vazias ignoradas", stats["linhas_vazias_ignoradas"]),
            (f"Total de registros na {stats['nome_base_candidata']}", stats["total_base_candidata"]),
            ("Candidatos ativos avaliados", stats["candidatos_ativos"]),
            ("Candidatos inativos/zerados separados", stats["candidatos_inativos"]),
            ("Candidatos órfãos ativos (fora da referência oficial)", stats["candidatos_orfaos_ativos"]),
            ("Proteção anti-colisão (base de referência oficial)", stats["protecao_anti_colisao"]),
            ("Confirmados (Alta Confiança) - Total", stats["confirmados_total"]),
            ("  -> Identificador divergente recuperado", stats["confirmados_id_recuperado"]),
            ("  -> Identificador já coincidia exatamente", stats["confirmados_id_correto"]),
            ("Registros em Revisão Manual", stats["revisao_manual_registros"]),
            ("Linhas candidatas em Revisão Manual", stats["revisao_manual_linhas"]),
            ("Sem correspondência encontrada - Total", stats["sem_correspondencia_total"]),
            ("  -> Localizados em registros inativos/zerados", stats["sem_correspondencia_em_inativos"]),
        ]
        resumo_df = pd.DataFrame(rows_summary, columns=["Indicador", "Valor"])

        start_row = 4
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        ws_resumo.cell(row=start_row, column=1, value="Indicador").fill = header_fill
        ws_resumo.cell(row=start_row, column=1).font = Font(color="FFFFFF", bold=True)
        ws_resumo.cell(row=start_row, column=2, value="Valor").fill = header_fill
        ws_resumo.cell(row=start_row, column=2).font = Font(color="FFFFFF", bold=True)
        for offset, (_, r) in enumerate(resumo_df.iterrows(), start=1):
            ws_resumo.cell(row=start_row + offset, column=1, value=r["Indicador"])
            ws_resumo.cell(row=start_row + offset, column=2, value=r["Valor"])

        guide_start = start_row + len(resumo_df) + 2
        ws_resumo.cell(row=guide_start, column=1, value="Guia rápido das abas:").font = Font(
            bold=True, size=12, color="1F4E78"
        )
        guide_lines = [
            (
                "Confirmados_Alta_Confianca",
                "Correspondências seguras por e-mail, identificador, nome exato ou combinação multi-sinal.",
            ),
            (
                "Revisao_Manual",
                "Casos ambíguos (nome parcial, variação ortográfica, homônimo ou colisão). Preencha DECISAO_EQUIPE como APROVAR ou REJEITAR.",
            ),
            (
                "Sem_Correspondencia",
                "Registros sem correspondência ativa localizada (informa se havia registro inativo associado quando aplicável).",
            ),
            (
                "Auditoria_Todas_Evidencias",
                "Log completo de todos os pares candidatos avaliados, útil quando há múltiplos registros associados.",
            ),
        ]
        for idx, (aba, desc) in enumerate(guide_lines, start=1):
            ws_resumo.cell(row=guide_start + idx, column=1, value=aba).font = Font(bold=True)
            ws_resumo.cell(row=guide_start + idx, column=2, value=desc)

        ws_resumo.column_dimensions["A"].width = 50
        ws_resumo.column_dimensions["B"].width = 88

        ws_conf = wb.create_sheet("Confirmados_Alta_Confianca")
        self._style_worksheet(ws_conf, result.confirmed, status_col="SITUACAO")

        ws_rev = wb.create_sheet("Revisao_Manual")
        self._style_worksheet(ws_rev, result.review, status_col="SITUACAO")

        ws_sem = wb.create_sheet("Sem_Correspondencia")
        self._style_worksheet(ws_sem, result.unmatched)

        ws_aud = wb.create_sheet("Auditoria_Todas_Evidencias")
        self._style_worksheet(ws_aud, result.audit, status_col="SITUACAO")

        try:
            wb.save(output_path)
        except PermissionError as exc:
            raise PermissionError(
                f"O arquivo '{output_path}' está aberto no Excel. Feche a planilha e tente novamente."
            ) from exc
        return output_path


class JsonSummaryExporter:
    """Exportador estruturado em JSON para integrações automatizadas."""

    def __init__(self, include_audit: bool = True) -> None:
        self._include_audit = include_audit

    def export(self, result: ReconciliationResult, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "report_title": result.report_title,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "stats": result.stats,
            "confirmed": result.confirmed.to_dict(orient="records"),
            "review": result.review.to_dict(orient="records"),
            "unmatched": result.unmatched.to_dict(orient="records"),
        }
        if self._include_audit:
            payload["audit"] = result.audit.to_dict(orient="records")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        return output_path


class ExporterFactory:
    """Fábrica extensível de exportadores por extensão de saída (OCP)."""

    def __init__(self) -> None:
        self._exporters: dict[str, ReportExporter] = {}

    def register(self, extension: str, exporter: ReportExporter) -> None:
        ext = extension.strip().lower()
        if not ext.startswith("."):
            ext = f".{ext}"
        self._exporters[ext] = exporter

    def get_exporter(self, output_path: Path) -> ReportExporter:
        suffix = output_path.suffix.lower() or ".xlsx"
        exporter = self._exporters.get(suffix)
        if exporter is None:
            supported = ", ".join(sorted(self._exporters.keys()))
            raise ValueError(
                f"Formato de relatório não suportado para '{output_path.name}'. Formatos aceitos: {supported}."
            )
        return exporter

    def export(self, result: ReconciliationResult, output_path: Path) -> Path:
        return self.get_exporter(output_path).export(result, output_path)

    @classmethod
    def create_default(cls) -> ExporterFactory:
        factory = cls()
        factory.register(".xlsx", ExcelReportExporter())
        factory.register(".json", JsonSummaryExporter())
        return factory
