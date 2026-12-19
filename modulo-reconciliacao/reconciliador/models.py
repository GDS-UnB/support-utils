"""Modelos de domínio agnósticos e imutáveis (Value Objects) para reconciliação de bases."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import pandas as pd


@dataclass(frozen=True)
class TargetRecord:
    """Registro da base principal (base de origem que se deseja conciliar/corrigir)."""

    row_idx: int
    identifier: str
    raw_identifier: str
    name: str
    norm_name: str
    tokens: tuple[str, ...]
    email: str
    email_low: str
    email_alpha: str
    email_domain: str
    extra_fields: tuple[tuple[str, Any], ...] = ()

    @property
    def first_token(self) -> str:
        return self.tokens[0] if self.tokens else ""

    @property
    def surnames(self) -> tuple[str, ...]:
        return self.tokens[1:]

    def extra_dict(self) -> dict[str, Any]:
        return dict(self.extra_fields)


@dataclass(frozen=True)
class CandidateRecord:
    """Registro da base candidata onde os dados correspondentes serão buscados."""

    idx: int
    identifier: str
    raw_identifier: str
    name: str
    norm_name: str
    tokens: tuple[str, ...]
    email: str
    email_low: str
    email_alpha: str
    email_domain: str
    priority_value: float
    extra_fields: tuple[tuple[str, Any], ...] = ()
    is_active: bool = True

    @property
    def first_token(self) -> str:
        return self.tokens[0] if self.tokens else ""

    @property
    def surnames(self) -> tuple[str, ...]:
        return self.tokens[1:]

    def extra_dict(self) -> dict[str, Any]:
        return dict(self.extra_fields)


@dataclass(frozen=True)
class ReferenceIndex:
    """Índice de consulta rápida da base de referência oficial (proteção anti-colisão)."""

    by_identifier: dict[str, str] = field(default_factory=dict)
    name_counts: Counter[tuple[str, ...]] = field(default_factory=Counter)
    first_surname_counts: Counter[tuple[str, str]] = field(default_factory=Counter)
    enabled: bool = False

    def belongs_to_other_reference(self, target_id: str, candidate_id: str) -> bool:
        """Indica se o identificador do candidato pertence a outro registro oficial."""
        return bool(
            self.enabled
            and candidate_id
            and candidate_id in self.by_identifier
            and candidate_id != target_id
        )

    def other_owner_name(self, candidate_id: str) -> str:
        """Retorna o nome do titular oficial de um identificador, se existir."""
        return self.by_identifier.get(candidate_id, "")

    def has_homonym(self, tokens: tuple[str, ...]) -> bool:
        """Indica se existem dois ou mais registros oficiais com os mesmos tokens nominais."""
        return bool(self.enabled and self.name_counts[tokens] > 1)

    def is_unique_first_surname(self, first: str, surname: str) -> bool:
        """Verifica se o par (primeiro_nome, sobrenome) é único na base de referência."""
        return self.first_surname_counts[(first, surname)] == 1


@dataclass(frozen=True)
class ReconciliationOptions:
    """Parâmetros configuráveis do motor de reconciliação."""

    filtrar_candidatos_ativos: bool = False
    valor_minimo_ativo: float = 0.0
    colunas_atividade_extra: tuple[str, ...] = ()
    tamanho_id_esperado: int = 9
    distancia_maxima_id: int = 2
    limiar_fuzzy_revisao_manual: int = 85
    dominios_institucionais: tuple[str, ...] = ("unb.br",)
    bloquear_id_divergente_sem_referencia: bool = False
    buscar_em_inativos_quando_sem_match: bool = True
    abrir_relatorio_ao_finalizar: bool = False

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ReconciliationOptions:
        doms = raw.get("dominios_institucionais", ["unb.br"])
        extra_act = raw.get("colunas_atividade_extra", ())
        # Retrocompatibilidade com chave antiga 'nota_minima_atividade' / 'distancia_maxima_matricula'
        has_legacy_nota = "nota_minima_atividade" in raw and "filtrar_candidatos_ativos" not in raw
        filtrar = bool(raw.get("filtrar_candidatos_ativos", has_legacy_nota))
        val_min = float(raw.get("valor_minimo_ativo", raw.get("nota_minima_atividade", 0.0)))
        dist_max = int(raw.get("distancia_maxima_id", raw.get("distancia_maxima_matricula", 2)))
        return cls(
            filtrar_candidatos_ativos=filtrar,
            valor_minimo_ativo=val_min,
            colunas_atividade_extra=tuple(str(c) for c in extra_act),
            tamanho_id_esperado=int(raw.get("tamanho_id_esperado", 9)),
            distancia_maxima_id=dist_max,
            limiar_fuzzy_revisao_manual=int(raw.get("limiar_fuzzy_revisao_manual", 85)),
            dominios_institucionais=tuple(str(d) for d in doms),
            bloquear_id_divergente_sem_referencia=bool(
                raw.get("bloquear_id_divergente_sem_referencia", False)
            ),
            buscar_em_inativos_quando_sem_match=bool(
                raw.get("buscar_em_inativos_quando_sem_match", True)
            ),
            abrir_relatorio_ao_finalizar=bool(raw.get("abrir_relatorio_ao_finalizar", False)),
        )


@dataclass(frozen=True)
class MatchContext:
    """Contexto compartilhado entre as regras de avaliação."""

    reference_index: ReferenceIndex
    options: ReconciliationOptions


@dataclass(frozen=True)
class MatchEvaluation:
    """Resultado imutável da avaliação de um par (TargetRecord, CandidateRecord)."""

    rule: str
    confidence: float
    tier: str  # "ALTA" | "REVISAO"
    situacao: str
    explanation: str


@dataclass(frozen=True)
class InactiveRecordMatch:
    """Registro inativo/zerado localizado na base candidata quando não houve match ativo."""

    record: CandidateRecord
    via: str


@dataclass(frozen=True)
class ReconciliationResult:
    """Saída consolidada da reconciliação com as 4 tabelas e estatísticas."""

    confirmed: pd.DataFrame
    review: pd.DataFrame
    unmatched: pd.DataFrame
    audit: pd.DataFrame
    stats: dict[str, Any]
    report_title: str = "Relatório de Reconciliação Multi-Sinal"

    def as_legacy_dict(self) -> dict[str, Any]:
        """Mantém compatibilidade com callers que esperam dicionário."""
        return {
            "confirmed": self.confirmed,
            "review": self.review,
            "unmatched": self.unmatched,
            "audit": self.audit,
            "stats": self.stats,
            "report_title": self.report_title,
        }
