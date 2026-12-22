"""Leitores tabulares extensíveis (Strategy + Factory), detecção de colunas e configuração."""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from support_utils.core.config import resolve_path
from support_utils.core.io import (
    CsvTabularReader,
    ExcelTabularReader,
    TabularReader,
    TabularReaderFactory,
)

from .normalizers import normalize_col_label

logger = logging.getLogger(__name__)

COLUMN_ALIASES: dict[str, tuple[list[str], bool]] = {
    "principal_id": (
        [
            "matricula",
            "matrícula",
            "matricula_limpa",
            "identificador",
            "identificador_externo",
            "id",
            "ra",
            "cpf",
            "codigo",
        ],
        False,
    ),
    "principal_nome": (
        ["nome", "nome completo", "nome_completo", "aluno", "nome do aluno", "participante", "usuario"],
        True,
    ),
    "principal_email": (["email", "e-mail", "endereco de e-mail", "endereço de e-mail"], False),
    "candidata_id": (
        [
            "matricula_limpa",
            "matricula",
            "matrícula",
            "identificador_externo",
            "identificador",
            "id",
            "ra",
            "cpf",
            "codigo",
        ],
        False,
    ),
    "candidata_nome": (
        ["nome", "nome_completo", "nome completo", "usuario", "aluno", "nome do aluno", "participante"],
        True,
    ),
    "candidata_email": (["email", "e-mail", "endereco de e-mail", "endereço de e-mail"], False),
    "candidata_valor_prioridade": (
        ["nota_parcial_100", "nota_parcial", "nota_final", "notafinal", "nota", "pontuacao", "score"],
        False,
    ),
    "referencia_id": (
        ["matricula", "matrícula", "identificador", "id", "ra", "cpf", "codigo"],
        True,
    ),
    "referencia_nome": (
        ["nome", "nome completo", "nome_completo", "aluno", "nome do aluno", "participante"],
        True,
    ),
}

DEFAULT_CONFIG: dict[str, Any] = {
    "contexto": {
        "titulo_relatorio": "Relatório de Reconciliação Multi-Sinal",
        "nome_base_principal": "Base Principal",
        "nome_base_candidata": "Base Candidata",
    },
    "arquivos": {
        "base_principal": "",
        "base_candidata": "",
        "base_referencia_oficial": "",
        "pasta_saida": "",
        "nome_relatorio": "Reconciliacao_Bases.xlsx",
    },
    "colunas": {
        "principal_id": "",
        "principal_nome": "",
        "principal_email": "",
        "principal_extras": [],
        "candidata_id": "",
        "candidata_nome": "",
        "candidata_email": "",
        "candidata_valor_prioridade": "",
        "candidata_extras": [],
        "referencia_id": "",
        "referencia_nome": "",
    },
    "opcoes": {
        "filtrar_candidatos_ativos": False,
        "valor_minimo_ativo": 0.0,
        "colunas_atividade_extra": [],
        "tamanho_id_esperado": 9,
        "distancia_maxima_id": 2,
        "limiar_fuzzy_revisao_manual": 85,
        "dominios_institucionais": ["unb.br"],
        "bloquear_id_divergente_sem_referencia": False,
        "buscar_em_inativos_quando_sem_match": True,
        "abrir_relatorio_ao_finalizar": False,
    },
}


def detect_column(
    df: pd.DataFrame,
    configured_name: str,
    aliases: Sequence[str],
    label: str,
    file_label: str,
    required: bool = True,
) -> str | None:
    """Encontra a coluna pelo nome configurado ou pelos aliases mais comuns."""
    col_map = {normalize_col_label(col): str(col) for col in df.columns}
    if configured_name and configured_name.strip():
        norm_cfg = normalize_col_label(configured_name)
        if norm_cfg in col_map:
            return col_map[norm_cfg]
        raise KeyError(
            f"A coluna configurada '{configured_name}' ({label}) não foi encontrada em {file_label}. "
            f"Colunas disponíveis: {list(df.columns)}"
        )

    for alias in aliases:
        norm_alias = normalize_col_label(alias)
        if norm_alias in col_map:
            return col_map[norm_alias]

    if required:
        raise KeyError(
            f"Não foi possível detectar automaticamente a coluna '{label}' em {file_label}. "
            f"Colunas disponíveis: {list(df.columns)}. "
            f"Informe o nome exato na seção 'colunas' do config_reconciliacao.json."
        )
    return None


def resolve_extra_columns(df: pd.DataFrame, requested: Sequence[str], exclude: set[str]) -> list[str]:
    """Resolve colunas extras solicitadas (suporta '*' para incluir todas as restantes)."""
    if not requested:
        return []
    if "*" in requested:
        return [str(c) for c in df.columns if str(c) not in exclude]

    col_map = {normalize_col_label(col): str(col) for col in df.columns}
    resolved: list[str] = []
    for item in requested:
        key = str(item).strip()
        if not key:
            continue
        actual = col_map.get(normalize_col_label(key))
        if actual is None:
            logger.warning("Coluna extra '%s' não encontrada; ignorando.", key)
            continue
        if actual not in resolved and actual not in exclude:
            resolved.append(actual)
    return resolved


def _migrate_legacy_config(user_cfg: dict[str, Any]) -> dict[str, Any]:
    """Traduz chaves legadas (alunos_sr, notas_app, sr_*, app_*, lista_*) para o schema genérico."""
    arq_in = dict(user_cfg.get("arquivos", {}))
    col_in = dict(user_cfg.get("colunas", {}))
    opt_in = dict(user_cfg.get("opcoes", {}))
    ctx_in = dict(user_cfg.get("contexto", {}))

    is_legacy_sr = "alunos_sr" in arq_in or "notas_app" in arq_in
    if "alunos_sr" in arq_in and "base_principal" not in arq_in:
        arq_in["base_principal"] = arq_in.pop("alunos_sr")
    if "notas_app" in arq_in and "base_candidata" not in arq_in:
        arq_in["base_candidata"] = arq_in.pop("notas_app")
    if "lista_matriculados" in arq_in and "base_referencia_oficial" not in arq_in:
        arq_in["base_referencia_oficial"] = arq_in.pop("lista_matriculados")

    col_renames = {
        "sr_matricula": "principal_id",
        "sr_nome": "principal_nome",
        "sr_email": "principal_email",
        "app_matricula_limpa": "candidata_id",
        "app_nome": "candidata_nome",
        "app_email": "candidata_email",
        "app_nota_parcial": "candidata_valor_prioridade",
        "lista_matricula": "referencia_id",
        "lista_nome": "referencia_nome",
    }
    for old_k, new_k in col_renames.items():
        if old_k in col_in and new_k not in col_in:
            col_in[new_k] = col_in.pop(old_k)

    if is_legacy_sr:
        if not col_in.get("principal_extras"):
            sr_nota = col_in.get("sr_nota_atual", "").strip()
            col_in["principal_extras"] = [sr_nota] if sr_nota else ["NotaFinal"]
        if not col_in.get("candidata_extras"):
            extras = [
                c
                for c in (
                    col_in.get("app_usuario_id", "").strip() or "usuario_id",
                    col_in.get("app_identificador", "").strip() or "identificador_externo",
                    "nota_parcial_100",
                    "nota_parcial_10",
                    "qtd_quizzes_realizados",
                    "semanas_reportadas",
                    "total_reportes",
                )
                if c
            ]
            col_in["candidata_extras"] = extras
        if "filtrar_candidatos_ativos" not in opt_in:
            opt_in["filtrar_candidatos_ativos"] = True
        if "colunas_atividade_extra" not in opt_in:
            opt_in["colunas_atividade_extra"] = ["qtd_quizzes_realizados", "total_reportes"]
        if not ctx_in.get("titulo_relatorio"):
            ctx_in["titulo_relatorio"] = (
                "Relatório de Reconciliação Multi-Sinal — Alunos com SR x Notas do App"
            )
            ctx_in.setdefault("nome_base_principal", "SR")
            ctx_in.setdefault("nome_base_candidata", "App")

    if "nota_minima_atividade" in opt_in and "valor_minimo_ativo" not in opt_in:
        opt_in["valor_minimo_ativo"] = opt_in.pop("nota_minima_atividade")
    if "distancia_maxima_matricula" in opt_in and "distancia_maxima_id" not in opt_in:
        opt_in["distancia_maxima_id"] = opt_in.pop("distancia_maxima_matricula")

    return {
        "contexto": {**DEFAULT_CONFIG["contexto"], **ctx_in},
        "arquivos": {**DEFAULT_CONFIG["arquivos"], **arq_in},
        "colunas": {**DEFAULT_CONFIG["colunas"], **col_in},
        "opcoes": {**DEFAULT_CONFIG["opcoes"], **opt_in},
    }


def load_config(config_path: Path) -> dict[str, Any]:
    """Carrega o JSON de configuração aplicando valores padrão e retrocompatibilidade."""
    with open(config_path, encoding="utf-8") as f:
        user_cfg = json.load(f)
    return _migrate_legacy_config(user_cfg)


__all__ = [
    "COLUMN_ALIASES",
    "DEFAULT_CONFIG",
    "CsvTabularReader",
    "ExcelTabularReader",
    "TabularReader",
    "TabularReaderFactory",
    "detect_column",
    "load_config",
    "resolve_extra_columns",
    "resolve_path",
]
