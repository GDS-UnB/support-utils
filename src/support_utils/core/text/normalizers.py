"""Funcoes puras de normalizacao de texto, cabecalhos e numeros sem I/O."""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

import pandas as pd

PARTICLES: frozenset[str] = frozenset({"DE", "DA", "DO", "DOS", "DAS", "E"})

GENERIC_SURNAMES: frozenset[str] = frozenset(
    {
        "SILVA",
        "SANTOS",
        "SOUZA",
        "SOUSA",
        "OLIVEIRA",
        "PEREIRA",
        "COSTA",
        "RODRIGUES",
        "ALMEIDA",
        "NASCIMENTO",
        "LIMA",
        "ARAUJO",
        "FERNANDES",
        "CARVALHO",
        "GOMES",
        "MARTINS",
        "ROCHA",
        "RIBEIRO",
        "ALVES",
        "MONTEIRO",
        "MENDES",
        "BARROS",
        "FREITAS",
        "BARBOSA",
        "PINTO",
        "MOURA",
        "CAVALCANTI",
        "DIAS",
        "CASTRO",
        "CAMPOS",
        "CARDOSO",
    }
)


def strip_accents(text: str) -> str:
    """Remove diacriticos via decomposicao Unicode NFD."""
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def normalize_col_label(text: Any) -> str:
    """Normaliza cabecalho de coluna para comparacao flexivel e case-insensitive."""
    if text is None or (isinstance(text, float) and math.isnan(text)):
        return ""
    cleaned = strip_accents(str(text).strip().lower())
    cleaned = re.sub(r"[_\-\s]+", " ", cleaned)
    return cleaned.strip()


def normalize_name(text: Any) -> str:
    """Remove acentos e pontuacoes, padronizando espacos e caixa alta."""
    if text is None or pd.isna(text):
        return ""
    text_str = strip_accents(str(text).strip().upper())
    text_str = re.sub(r"[^\w\s]", " ", text_str)
    return re.sub(r"\s+", " ", text_str).strip()


def significant_tokens(norm_name: str) -> list[str]:
    """Retorna tokens relevantes do nome (removendo preposicoes)."""
    if not norm_name:
        return []
    return [tok for tok in norm_name.split() if tok not in PARTICLES]


def strip_trailing_dot_zero(val: Any) -> str:
    """Remove apenas o sufixo final '.0' herdado de floats, preservando pontos anteriores."""
    if val is None or pd.isna(val):
        return ""
    text = str(val).strip()
    if text.endswith(".0"):
        return text.removesuffix(".0")
    return text


def clean_digits(val: Any) -> str:
    """Extrai apenas digitos numericos, removendo sufixo '.0' de floats."""
    s = strip_trailing_dot_zero(val)
    if not s:
        return ""
    return re.sub(r"\D", "", s)


def parse_float(val: Any) -> float:
    """Converte string numerica com ponto ou virgula para float (retorna 0.0 se invalido)."""
    if val is None or pd.isna(val):
        return 0.0
    s = str(val).strip()
    if not s:
        return 0.0
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        num = float(s)
        return 0.0 if math.isnan(num) else num
    except ValueError:
        return 0.0
