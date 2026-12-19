"""Presenter MVP para aprovacao interativa e correcao da tabela base."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_REC_DIR = _REPO_ROOT / "modulo-reconciliacao"
for _p in (_REPO_ROOT, _REC_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from reconciliador import (  # noqa: E402
    ApplyResult,
    ApprovalDecision,
    DecisionValue,
    FieldUpdateSpec,
    ReviewDecisionApplier,
    TabularReaderFactory,
)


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
                        f"Ja existe outro candidato aprovado para '{current.target_name}' "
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
