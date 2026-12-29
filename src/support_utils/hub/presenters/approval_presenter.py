"""Presenter MVP para aprovacao interativa e correcao da tabela base."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from support_utils.core.text import clean_digits, normalize_col_label, normalize_name, strip_accents
from support_utils.reconciler import (
    ApplyResult,
    ApprovalDecision,
    DecisionValue,
    FieldUpdateSpec,
    ReviewDecisionApplier,
    SourceTier,
    TabularReaderFactory,
)

DecisionFilterMode = Literal["revisao", "pendentes", "alta", "aprovados", "rejeitados", "todos"]

_RESERVED_DETAIL_KEYS: frozenset[str] = frozenset(
    {
        "identificador_principal",
        "nome_principal",
        "email_principal",
        "identificador_candidata",
        "nome_candidata",
        "email_candidata",
        "regra_match",
        "confianca",
        "explicacao_humana",
        "tipo_divergencia_id",
        "outros_registros_associados",
        "situacao",
    }
)


@dataclass(frozen=True)
class DecisionDetail:
    """Detalhes comparativos estruturados (Original x Proposta) para inspecao humana."""

    index: int
    decision: DecisionValue
    source_tier: SourceTier
    rule: str
    confidence: float
    explanation: str
    divergence_type: str
    extra_records_note: str
    original_id: str
    proposed_id: str
    id_differs: bool
    original_name: str
    proposed_name: str
    name_differs: bool
    original_email: str
    proposed_email: str
    email_differs: bool
    base_row_found: bool
    update_preview: tuple[str, str, str] | None
    extra_fields: tuple[tuple[str, str], ...]


def _clean_text(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


class ApprovalPresenter:
    """Gerencia aprovacoes em lote, decisoes manuais e prevencao de conflitos."""

    def __init__(self, applier: ReviewDecisionApplier | None = None) -> None:
        self._reader = TabularReaderFactory.create_default()
        self._applier = applier or ReviewDecisionApplier()
        self.base_df: pd.DataFrame = pd.DataFrame()
        self.base_path: Path | None = None
        self.decisions: list[ApprovalDecision] = []
        self._history: list[tuple[int, DecisionValue]] = []

    def load_base(self, base_path: Path) -> list[str]:
        self.base_path = Path(base_path)
        self.base_df = self._reader.read(self.base_path)
        return [str(c) for c in self.base_df.columns]

    def load_reconciliation(self, xlsx_path: Path, approve_high_confidence: bool = True) -> tuple[int, int]:
        conf_df, rev_df = self._applier.load_reconciliation_workbook(xlsx_path, reader_factory=self._reader)
        self.decisions = self._applier.decisions_from_dataframes(
            conf_df, rev_df, approve_high_confidence=approve_high_confidence
        )
        self._history.clear()
        return len(conf_df), len(rev_df)

    def available_source_columns(self) -> list[str]:
        cols: list[str] = []
        for dec in self.decisions:
            for k in dec.candidate_row:
                if k not in cols:
                    cols.append(k)
        return cols

    def set_all_high_confidence(self, approve: bool) -> None:
        new_val: DecisionValue = "APROVAR" if approve else "PENDENTE"
        updated: list[ApprovalDecision] = []
        for dec in self.decisions:
            if dec.source_tier == "ALTA_CONFIANCA":
                updated.append(
                    ApprovalDecision(
                        target_key=dec.target_key,
                        target_name=dec.target_name,
                        candidate_row=dec.candidate_row,
                        decision=new_val,
                        source_tier=dec.source_tier,
                        rule=dec.rule,
                        confidence=dec.confidence,
                        explanation=dec.explanation,
                    )
                )
            else:
                updated.append(dec)
        self.decisions = updated

    def set_decision(self, index: int, value: DecisionValue) -> str | None:
        """Atualiza decisao de um item impedindo aprovar dois candidatos para o mesmo registro."""
        if not (0 <= index < len(self.decisions)):
            return "Indice de decisao invalido."
        current = self.decisions[index]
        if value == "APROVAR":
            target_id = (current.target_key.strip(), current.target_name.strip().upper())
            for other_idx, other in enumerate(self.decisions):
                if other_idx == index:
                    continue
                other_id = (other.target_key.strip(), other.target_name.strip().upper())
                if other.decision == "APROVAR" and other_id == target_id:
                    return (
                        f"Já existe outro candidato aprovado para '{current.target_name}' "
                        f"({current.target_key}). Rejeite o anterior antes de aprovar este."
                    )
        self._history.append((index, current.decision))
        self.decisions[index] = ApprovalDecision(
            target_key=current.target_key,
            target_name=current.target_name,
            candidate_row=current.candidate_row,
            decision=value,
            source_tier=current.source_tier,
            rule=current.rule,
            confidence=current.confidence,
            explanation=current.explanation,
        )
        return None

    def undo_last_decision(self) -> bool:
        """Desfaz a ultima decisao individual (Nielsen #3 — Controle e liberdade)."""
        if not self._history:
            return False
        idx, prev_val = self._history.pop()
        dec = self.decisions[idx]
        self.decisions[idx] = ApprovalDecision(
            target_key=dec.target_key,
            target_name=dec.target_name,
            candidate_row=dec.candidate_row,
            decision=prev_val,
            source_tier=dec.source_tier,
            rule=dec.rule,
            confidence=dec.confidence,
            explanation=dec.explanation,
        )
        return True

    def summary_counts(self) -> dict[str, int]:
        return {
            "alta_aprovados": sum(
                1 for d in self.decisions if d.source_tier == "ALTA_CONFIANCA" and d.decision == "APROVAR"
            ),
            "manual_aprovados": sum(
                1 for d in self.decisions if d.source_tier == "REVISAO_MANUAL" and d.decision == "APROVAR"
            ),
            "rejeitados": sum(1 for d in self.decisions if d.decision == "REJEITAR"),
            "pendentes": sum(1 for d in self.decisions if d.decision == "PENDENTE"),
        }

    def _find_row_by_digits_key(self, actual_key: str, clean_k: str) -> pd.Series | None:
        if not clean_k:
            return None
        for pos in range(len(self.base_df)):
            if clean_digits(self.base_df.iloc[pos][actual_key]) == clean_k:
                return self.base_df.iloc[pos]
        return None

    def _find_row_by_name(self, target_name: str) -> pd.Series | None:
        if not target_name:
            return None
        name_col = next(
            (str(c) for c in self.base_df.columns if normalize_col_label(c) in ("nome", "nome completo")),
            None,
        )
        if not name_col:
            return None
        norm_target = normalize_name(target_name)
        for pos in range(len(self.base_df)):
            if normalize_name(self.base_df.iloc[pos][name_col]) == norm_target:
                return self.base_df.iloc[pos]
        return None

    def _find_base_row(
        self,
        key_column: str,
        target_key: str,
        target_name: str,
    ) -> pd.Series | None:
        if self.base_df.empty or not key_column.strip():
            return None
        norm_cols = {normalize_col_label(c): str(c) for c in self.base_df.columns}
        actual_key = norm_cols.get(normalize_col_label(key_column))
        if actual_key is None:
            return None
        by_key = self._find_row_by_digits_key(actual_key, clean_digits(target_key))
        if by_key is not None:
            return by_key
        return self._find_row_by_name(target_name)

    def _build_update_preview(
        self,
        base_row: pd.Series | None,
        candidate_row: dict[str, Any],
        target_column: str,
        source_column: str,
    ) -> tuple[str, str, str] | None:
        if base_row is None or not target_column.strip() or not source_column.strip():
            return None
        tgt_norm = normalize_col_label(target_column)
        tgt_actual = next(
            (str(c) for c in self.base_df.columns if normalize_col_label(c) == tgt_norm),
            None,
        )
        src_norm = normalize_col_label(source_column)
        src_actual = next(
            (k for k in candidate_row if normalize_col_label(k) == src_norm),
            None,
        )
        if tgt_actual is None or src_actual is None:
            return None
        return (tgt_actual, _clean_text(base_row[tgt_actual]), _clean_text(candidate_row[src_actual]))

    def get_decision_detail(
        self,
        index: int,
        key_column: str = "",
        target_column: str = "",
        source_column: str = "",
    ) -> DecisionDetail:
        """Retorna visao comparativa completa (Original x Proposta) para exibicao no pop-up."""
        if not (0 <= index < len(self.decisions)):
            raise IndexError(f"Indice de decisao invalido: {index}.")
        dec = self.decisions[index]
        row = dec.candidate_row
        norm_row = {normalize_col_label(k): v for k, v in row.items()}

        orig_id = _clean_text(norm_row.get("identificador principal")) or dec.target_key.strip()
        prop_id = _clean_text(norm_row.get("identificador candidata"))
        orig_name = _clean_text(norm_row.get("nome principal")) or dec.target_name.strip()
        prop_name = _clean_text(norm_row.get("nome candidata"))
        orig_email = _clean_text(norm_row.get("email principal"))
        prop_email = _clean_text(norm_row.get("email candidata"))

        id_differs = bool(orig_id or prop_id) and clean_digits(orig_id) != clean_digits(prop_id)
        name_differs = bool(orig_name or prop_name) and normalize_name(orig_name) != normalize_name(prop_name)
        email_differs = bool(orig_email or prop_email) and orig_email.lower() != prop_email.lower()

        base_row = self._find_base_row(key_column, orig_id, orig_name)
        preview = self._build_update_preview(base_row, row, target_column, source_column)

        extra_fields = tuple(
            (str(k), _clean_text(v))
            for k, v in row.items()
            if str(k).strip().lower() not in _RESERVED_DETAIL_KEYS
            and "DECISAO_EQUIPE" not in str(k).upper()
            and _clean_text(v) != ""
        )

        return DecisionDetail(
            index=index,
            decision=dec.decision,
            source_tier=dec.source_tier,
            rule=dec.rule,
            confidence=dec.confidence,
            explanation=dec.explanation or _clean_text(norm_row.get("explicacao humana")),
            divergence_type=_clean_text(norm_row.get("tipo divergencia id")),
            extra_records_note=_clean_text(norm_row.get("outros registros associados")),
            original_id=orig_id,
            proposed_id=prop_id,
            id_differs=id_differs,
            original_name=orig_name,
            proposed_name=prop_name,
            name_differs=name_differs,
            original_email=orig_email,
            proposed_email=prop_email,
            email_differs=email_differs,
            base_row_found=base_row is not None,
            update_preview=preview,
            extra_fields=extra_fields,
        )

    @staticmethod
    def _matches_filter_mode(dec: ApprovalDecision, mode: DecisionFilterMode) -> bool:
        if mode == "revisao":
            return dec.source_tier == "REVISAO_MANUAL" or dec.decision == "PENDENTE"
        if mode == "pendentes":
            return dec.decision == "PENDENTE"
        if mode == "alta":
            return dec.source_tier == "ALTA_CONFIANCA"
        if mode == "aprovados":
            return dec.decision == "APROVAR"
        if mode == "rejeitados":
            return dec.decision == "REJEITAR"
        return True

    @staticmethod
    def _matches_query(dec: ApprovalDecision, norm_query: str) -> bool:
        if not norm_query:
            return True
        norm_row = {normalize_col_label(k): v for k, v in dec.candidate_row.items()}
        haystack = " ".join(
            [
                dec.target_key,
                dec.target_name,
                dec.rule,
                _clean_text(norm_row.get("email principal")),
                _clean_text(norm_row.get("email candidata")),
                _clean_text(norm_row.get("nome candidata")),
                _clean_text(norm_row.get("identificador candidata")),
            ]
        )
        return norm_query in strip_accents(haystack).lower()

    def filter_decisions(
        self,
        *,
        mode: DecisionFilterMode = "revisao",
        query: str = "",
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[tuple[int, ApprovalDecision]], int, int]:
        """Filtra, ordena (revisao/pendentes primeiro) e pagina preservando indices reais."""
        norm_query = strip_accents(query.strip()).lower()
        filtered = [
            (idx, dec)
            for idx, dec in enumerate(self.decisions)
            if self._matches_filter_mode(dec, mode) and self._matches_query(dec, norm_query)
        ]
        if mode in ("revisao", "todos"):
            filtered.sort(
                key=lambda item: (
                    0 if item[1].decision == "PENDENTE" else 1,
                    0 if item[1].source_tier == "REVISAO_MANUAL" else 1,
                    item[0],
                )
            )
        total_filtered = len(filtered)
        safe_size = max(1, page_size)
        total_pages = max(1, math.ceil(total_filtered / safe_size))
        safe_page = max(1, min(total_pages, page))
        start = (safe_page - 1) * safe_size
        return filtered[start : start + safe_size], total_filtered, total_pages

    @staticmethod
    def next_index_in_order(
        current_index: int,
        ordered_indices: Sequence[int],
        delta: int,
    ) -> int | None:
        """Retorna o proximo/anterior indice real dentro da ordem filtrada atual."""
        if current_index not in ordered_indices:
            return None
        pos = ordered_indices.index(current_index) + delta
        if 0 <= pos < len(ordered_indices):
            return ordered_indices[pos]
        return None

    def validate_before_export(
        self,
        key_column: str,
        target_column: str,
        source_column: str,
    ) -> str | None:
        """Validação preventiva antes de gerar a planilha corrigida."""
        if self.base_df.empty or self.base_path is None:
            return "Carregue a tabela base para continuar."
        if not self.decisions:
            return "Carregue o relatório Excel da reconciliação."
        if not key_column.strip() or not target_column.strip() or not source_column.strip():
            return "Escolha a chave, a coluna da base e o valor de origem."
        return None

    def apply_and_export(
        self,
        key_column: str,
        field_updates: Sequence[FieldUpdateSpec],
        output_path: Path,
        output_format: Literal["xlsx", "csv"] = "xlsx",
        name_column: str | None = None,
    ) -> tuple[ApplyResult, Path]:
        if self.base_df.empty:
            raise ValueError("Carregue a tabela base antes de aplicar as correcoes.")
        result = self._applier.apply(
            self.base_df,
            key_column=key_column,
            decisions=self.decisions,
            field_updates=field_updates,
            name_column=name_column,
        )
        saved = self._applier.export_corrected(result, output_path, output_format=output_format)
        return result, saved
