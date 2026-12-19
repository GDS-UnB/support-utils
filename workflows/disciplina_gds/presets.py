"""Presets independentes da Disciplina GDS (UnB) para uso opcional nos modulos genericos."""

from __future__ import annotations

from typing import Any


def get_gds_pdf_preset() -> dict[str, Any]:
    """Preset independente para extrair listas de presenca em PDF do SIGAA."""
    return {
        "opcoes": {
            "extrator": "pdfplumber",
            "estrategia": "lattice",
            "formato_saida": "ambos",
            "deduplicar_cabecalhos": True,
            "limpar_espacos_quebras": True,
            "normalizar_colunas": True,
        }
    }


def get_gds_eventos_unification_preset() -> dict[str, Any]:
    """Preset independente para consolidar planilhas de eventos GDS para o PowerBI."""
    return {
        "include_origin": True,
        "output_format": "xlsx",
        "column_mapping": {
            "NOME": ["NOME COMPLETO", "NOME", "NOME_COMPLETO", "PARTICIPANTE"],
            "MATRICULA": ["MATRÍCULA", "MATRICULA", "RA"],
            "EMAIL": ["EMAIL", "E-MAIL", "ENDEREÇO DE E-MAIL"],
            "ORIGEM": ["ARQUIVO_ORIGEM", "ORIGEM"],
        },
        "validations": [
            {
                "column": "MATRICULA",
                "preset": "matricula_unb_9d",
            }
        ],
    }


def get_gds_sr_reconciliation_preset() -> dict[str, Any]:
    """Preset independente para reconciliar alunos com SR x exportacao Metabase (GDS/UnB)."""
    return {
        "contexto": {
            "titulo_relatorio": "Reconciliacao Disciplina GDS — Alunos com SR x Notas do App",
            "nome_base_principal": "SR",
            "nome_base_candidata": "App (Metabase)",
        },
        "colunas": {
            "principal_id": "matricula",
            "principal_nome": "nome",
            "principal_email": "",
            "principal_extras": ["NotaFinal", "Frequencia (%)", "Mencao"],
            "candidata_id": "matricula_limpa",
            "candidata_nome": "nome",
            "candidata_email": "email",
            "candidata_valor_prioridade": "nota_parcial_100",
            "candidata_extras": [
                "usuario_id",
                "identificador_externo",
                "nota_parcial_100",
                "nota_parcial_10",
                "qtd_quizzes_realizados",
                "semanas_reportadas",
                "total_reportes",
            ],
            "referencia_id": "MATRÍCULA",
            "referencia_nome": "NOME",
        },
        "opcoes": {
            "filtrar_candidatos_ativos": True,
            "valor_minimo_ativo": 0.0,
            "colunas_atividade_extra": ["qtd_quizzes_realizados", "total_reportes"],
            "tamanho_id_esperado": 9,
            "distancia_maxima_id": 2,
            "limiar_fuzzy_revisao_manual": 85,
            "dominios_institucionais": ["unb.br"],
            "bloquear_id_divergente_sem_referencia": False,
            "buscar_em_inativos_quando_sem_match": True,
        },
    }
