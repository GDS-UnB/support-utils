"""Aplicador de decisoes de reconciliacao sobre uma tabela base alvo (auditoria completa)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from support_utils.core.io import CsvTabularWriter, SheetSpec, StyledExcelWriter, TabularReaderFactory
from support_utils.core.text import clean_digits, normalize_col_label, normalize_name

DecisionValue = Literal["APROVAR", "REJEITAR", "PENDENTE"]
SourceTier = Literal["ALTA_CONFIANCA", "REVISAO_MANUAL"]

DECISION_COLUMN_PREFIX = "DECISAO_EQUIPE"


@dataclass(frozen=True)
class FieldUpdateSpec:
    """Define qual coluna da tabela base sera atualizada com qual coluna da reconciliacao."""

    target_column: str
    source_column: str


@dataclass(frozen=True)
class ApprovalDecision:
    """Decisao humana ou em lote referente a um par (registro base, registro candidato)."""

    target_key: str
    target_name: str
    candidate_row: dict[str, Any]
    decision: DecisionValue
    source_tier: SourceTier
    rule: str = ""
    confidence: float = 0.0
    explanation: str = ""


@dataclass(frozen=True)
class ApplyResult:
    """Saida consolidada da aplicacao das decisoes sobre a tabela base."""

    corrected_df: pd.DataFrame
    changelog_df: pd.DataFrame
    stats: dict[str, Any]


def _normalize_decision_label(raw: Any) -> DecisionValue:
    text = str(raw or "").strip().upper()
    if text in ("APROVAR", "APROVADO", "SIM", "S", "OK", "A"):
        return "APROVAR"
    if text in ("REJEITAR", "REJEITADO", "NAO", "NÃO", "N", "R"):
        return "REJEITAR"
    return "PENDENTE"


def _row_identity(key: str, name: str) -> str:
    clean_k = clean_digits(key)
    norm_n = normalize_name(name)
    return f"{clean_k}|{norm_n}"


class ReviewDecisionApplier:
    """Aplica aprovacoes de Alta Confianca e Revisao Manual sobre a tabela base original."""

    @staticmethod
    def load_reconciliation_workbook(
        xlsx_path: Path,
        reader_factory: TabularReaderFactory | None = None,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Carrega as abas Confirmados_Alta_Confianca e Revisao_Manual de um relatorio .xlsx."""
        factory = reader_factory or TabularReaderFactory.create_default()
        confirmed_df = factory.read(xlsx_path, sheet_name="Confirmados_Alta_Confianca")
        review_df = factory.read(xlsx_path, sheet_name="Revisao_Manual")
        if "SITUACAO" not in confirmed_df.columns:
            confirmed_df = pd.DataFrame()
        if "SITUACAO" not in review_df.columns:
            review_df = pd.DataFrame()
        return confirmed_df, review_df

    @staticmethod
    def decisions_from_dataframes(
        confirmed_df: pd.DataFrame,
        review_df: pd.DataFrame,
        approve_high_confidence: bool = True,
    ) -> list[ApprovalDecision]:
        """Converte abas de reconciliacao em lista de ApprovalDecision."""
        decisions: list[ApprovalDecision] = []

        if not confirmed_df.empty:
            for rec in confirmed_df.to_dict(orient="records"):
                row = {str(k): v for k, v in rec.items()}
                decisions.append(
                    ApprovalDecision(
                        target_key=str(row.get("identificador_principal", "")).strip(),
                        target_name=str(row.get("nome_principal", "")).strip(),
                        candidate_row=row,
                        decision="APROVAR" if approve_high_confidence else "PENDENTE",
                        source_tier="ALTA_CONFIANCA",
                        rule=str(row.get("REGRA_MATCH", "")).strip(),
                        confidence=float(row.get("CONFIANCA", 0.0) or 0.0),
                        explanation=str(row.get("EXPLICACAO_HUMANA", "")).strip(),
                    )
                )

        if not review_df.empty:
            decision_col = next(
                (str(c) for c in review_df.columns if DECISION_COLUMN_PREFIX in str(c).upper()),
                None,
            )
            for rec in review_df.to_dict(orient="records"):
                row = {str(k): v for k, v in rec.items()}
                raw_dec = row.get(decision_col, "") if decision_col else ""
                decisions.append(
                    ApprovalDecision(
                        target_key=str(row.get("identificador_principal", "")).strip(),
                        target_name=str(row.get("nome_principal", "")).strip(),
                        candidate_row=row,
                        decision=_normalize_decision_label(raw_dec),
                        source_tier="REVISAO_MANUAL",
                        rule=str(row.get("REGRA_MATCH", "")).strip(),
                        confidence=float(row.get("CONFIANCA", 0.0) or 0.0),
                        explanation=str(row.get("EXPLICACAO_HUMANA", "")).strip(),
                    )
                )

        return decisions

    @staticmethod
    def _resolve_column(df: pd.DataFrame, col_name: str, label: str) -> str:
        norm_map = {normalize_col_label(c): str(c) for c in df.columns}
        actual = norm_map.get(normalize_col_label(col_name))
        if actual is None:
            raise KeyError(
                f"Coluna '{col_name}' ({label}) nao encontrada. Colunas disponiveis: {list(df.columns)}"
            )
        return actual

    @staticmethod
    def _index_approved_decisions(
        decisions: Sequence[ApprovalDecision],
    ) -> tuple[dict[str, ApprovalDecision], int, int, int, int]:
        approved_by_target: dict[str, ApprovalDecision] = {}
        rejected_count = 0
        pending_count = 0
        high_approved = 0
        manual_approved = 0

        for dec in decisions:
            if dec.decision == "REJEITAR":
                rejected_count += 1
                continue
            if dec.decision == "PENDENTE":
                pending_count += 1
                continue
            identity = _row_identity(dec.target_key, dec.target_name)
            if identity in approved_by_target:
                raise ValueError(
                    f"Conflito de decisao: existem duas aprovacoes para o registro "
                    f"'{dec.target_name}' (chave '{dec.target_key}'). "
                    "Aprove apenas um candidato por registro."
                )
            approved_by_target[identity] = dec
            if dec.source_tier == "ALTA_CONFIANCA":
                high_approved += 1
            else:
                manual_approved += 1
        return approved_by_target, rejected_count, pending_count, high_approved, manual_approved

    @staticmethod
    def _build_base_indices(
        corrected: pd.DataFrame,
        actual_key_col: str,
        actual_name_col: str | None,
    ) -> tuple[dict[str, list[int]], dict[str, list[int]]]:
        id_to_positions: dict[str, list[int]] = {}
        name_to_positions: dict[str, list[int]] = {}
        for pos in range(len(corrected)):
            k_val = clean_digits(corrected.iloc[pos][actual_key_col])
            if k_val:
                id_to_positions.setdefault(k_val, []).append(pos)
            if actual_name_col is None:
                continue
            n_val = normalize_name(corrected.iloc[pos][actual_name_col])
            if n_val:
                name_to_positions.setdefault(n_val, []).append(pos)
        return id_to_positions, name_to_positions

    @staticmethod
    def _apply_decision_to_row(
        corrected: pd.DataFrame,
        row_pos: int,
        dec: ApprovalDecision,
        resolved_updates: Sequence[FieldUpdateSpec],
        timestamp: str,
    ) -> list[dict[str, Any]]:
        changes: list[dict[str, Any]] = []
        for upd in resolved_updates:
            src_col_norm = normalize_col_label(upd.source_column)
            src_actual = next(
                (k for k in dec.candidate_row if normalize_col_label(k) == src_col_norm),
                None,
            )
            if src_actual is None:
                raise KeyError(
                    f"Coluna origem '{upd.source_column}' nao existe no registro de reconciliacao."
                )
            old_val = corrected.iloc[row_pos][upd.target_column]
            new_val = dec.candidate_row[src_actual]
            if str(old_val) == str(new_val):
                continue
            corrected.iat[row_pos, int(corrected.columns.get_loc(upd.target_column))] = str(new_val)
            changes.append(
                {
                    "linha_base": row_pos + 2,
                    "chave": dec.target_key,
                    "nome": dec.target_name,
                    "coluna": upd.target_column,
                    "valor_anterior": str(old_val),
                    "valor_novo": str(new_val),
                    "origem_decisao": dec.source_tier,
                    "regra_match": dec.rule,
                    "timestamp": timestamp,
                }
            )
        return changes

    def apply(
        self,
        base_df: pd.DataFrame,
        key_column: str,
        decisions: Sequence[ApprovalDecision],
        field_updates: Sequence[FieldUpdateSpec],
        name_column: str | None = None,
    ) -> ApplyResult:
        """Aplica decisoes aprovadas sobre uma copia da tabela base, preservando o restante."""
        if not field_updates:
            raise ValueError("Selecione pelo menos uma coluna para atualizar na tabela base.")

        actual_key_col = self._resolve_column(base_df, key_column, "chave da tabela base")
        actual_name_col = (
            self._resolve_column(base_df, name_column, "nome da tabela base") if name_column else None
        )
        resolved_updates = [
            FieldUpdateSpec(
                target_column=self._resolve_column(base_df, spec.target_column, "coluna destino"),
                source_column=spec.source_column,
            )
            for spec in field_updates
        ]

        approved_by_target, rejected_count, pending_count, high_approved, manual_approved = (
            self._index_approved_decisions(decisions)
        )
        corrected = base_df.copy()
        id_to_positions, name_to_positions = self._build_base_indices(
            corrected, actual_key_col, actual_name_col
        )

        changelog_rows: list[dict[str, Any]] = []
        not_found: list[str] = []
        timestamp = datetime.now().isoformat(timespec="seconds")
        updated_records = 0

        for dec in approved_by_target.values():
            clean_k = clean_digits(dec.target_key)
            positions = id_to_positions.get(clean_k, []) if clean_k else []
            if not positions and dec.target_name:
                positions = name_to_positions.get(normalize_name(dec.target_name), [])
            if not positions:
                not_found.append(f"{dec.target_key} / {dec.target_name}")
                continue
            changes = self._apply_decision_to_row(corrected, positions[0], dec, resolved_updates, timestamp)
            if changes:
                updated_records += 1
                changelog_rows.extend(changes)

        changelog_df = pd.DataFrame(changelog_rows)
        stats: dict[str, Any] = {
            "total_linhas_base": len(base_df),
            "aprovados_alta_confianca": high_approved,
            "aprovados_revisao_manual": manual_approved,
            "rejeitados": rejected_count,
            "pendentes": pending_count,
            "registros_atualizados": updated_records,
            "alteracoes_celulas": len(changelog_rows),
            "nao_localizados_na_base": len(not_found),
            "lista_nao_localizados": not_found,
        }
        return ApplyResult(corrected_df=corrected, changelog_df=changelog_df, stats=stats)

    @staticmethod
    def export_corrected(
        apply_result: ApplyResult,
        output_path: Path,
        output_format: Literal["xlsx", "csv"] = "xlsx",
    ) -> Path:
        """Exporta planilha base corrigida + auditoria de alteracoes aplicadas."""
        path = Path(output_path)
        if output_format == "csv":
            csv_out = CsvTabularWriter().write(
                [SheetSpec(title="Base_Corrigida", df=apply_result.corrected_df)],
                path.with_suffix(".csv"),
            )
            audit_path = path.with_name(f"{path.stem}_Auditoria.xlsx")
            StyledExcelWriter().write(
                [SheetSpec(title="Auditoria_Alteracoes", df=apply_result.changelog_df)],
                audit_path,
            )
            return csv_out

        resumo_df = pd.DataFrame(
            [
                ("Total de linhas na base", apply_result.stats.get("total_linhas_base", 0)),
                ("Aprovados (Alta Confianca)", apply_result.stats.get("aprovados_alta_confianca", 0)),
                ("Aprovados (Revisao Manual)", apply_result.stats.get("aprovados_revisao_manual", 0)),
                ("Rejeitados", apply_result.stats.get("rejeitados", 0)),
                ("Pendentes", apply_result.stats.get("pendentes", 0)),
                ("Registros efetivamente atualizados", apply_result.stats.get("registros_atualizados", 0)),
                ("Total de celulas alteradas", apply_result.stats.get("alteracoes_celulas", 0)),
                ("Aprovados nao localizados na base", apply_result.stats.get("nao_localizados_na_base", 0)),
            ],
            columns=["Indicador", "Valor"],
        )
        sheets = [
            SheetSpec(title="Resumo", df=resumo_df),
            SheetSpec(title="Base_Corrigida", df=apply_result.corrected_df),
            SheetSpec(
                title="Auditoria_Alteracoes",
                df=apply_result.changelog_df,
                status_col="origem_decisao",
                status_fills={"ALTA_CONFIANCA": "E2EFDA", "REVISAO_MANUAL": "FFF2CC"},
            ),
        ]
        return StyledExcelWriter().write(sheets, path.with_suffix(".xlsx"))
