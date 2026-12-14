"""Funções puras de normalização textual, limpeza numérica e métricas de similaridade."""

from __future__ import annotations

import math
import re
from typing import Any, Sequence
import unicodedata

import pandas as pd
from rapidfuzz import distance, fuzz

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
    """Remove diacríticos via decomposição Unicode NFD."""
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def normalize_col_label(text: Any) -> str:
    """Normaliza cabeçalho de coluna para comparação flexível."""
    if text is None or (isinstance(text, float) and math.isnan(text)):
        return ""
    cleaned = strip_accents(str(text).strip().lower())
    cleaned = re.sub(r"[_\-\s]+", " ", cleaned)
    return cleaned.strip()


def normalize_name(text: Any) -> str:
    """Remove acentos e pontuações, padronizando espaços e caixa alta."""
    if text is None or pd.isna(text):
        return ""
    text_str = strip_accents(str(text).strip().upper())
    text_str = re.sub(r"[^\w\s]", " ", text_str)
    return re.sub(r"\s+", " ", text_str).strip()


def significant_tokens(norm_name: str) -> list[str]:
    """Retorna tokens relevantes do nome (removendo preposições)."""
    if not norm_name:
        return []
    return [tok for tok in norm_name.split() if tok not in PARTICLES]


def clean_digits(val: Any) -> str:
    """Extrai apenas dígitos numéricos, removendo sufixo '.0' de floats."""
    if val is None or pd.isna(val):
        return ""
    s = str(val).strip()
    if s.endswith(".0"):
        s = s[:-2]
    return re.sub(r"\D", "", s)


def parse_float(val: Any) -> float:
    """Converte string numérica com ponto ou vírgula para float."""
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


def email_local_alpha(email: str) -> str:
    """Extrai a parte local do e-mail normalizada com apenas letras ASCII [a-z]."""
    if not email:
        return ""
    local = email.strip().lower().split("@", 1)[0]
    local = strip_accents(local)
    return re.sub(r"[^a-z]", "", local)


def email_domain(email: str) -> str:
    """Extrai o domínio do e-mail em minúsculo."""
    if not email or "@" not in email:
        return ""
    return email.strip().lower().split("@", 1)[1]


def is_institutional_domain(domain: str, institutional_domains: Sequence[str]) -> bool:
    """Verifica se o domínio pertence a um dos domínios institucionais configurados."""
    if not domain:
        return False
    dom_low = domain.lower()
    for base in institutional_domains:
        b = base.strip().lower().lstrip(".")
        if b and (dom_low == b or dom_low.endswith(f".{b}")):
            return True
    return False


def email_contains_identifier(email: str, identifier: str, min_len: int = 5) -> bool:
    """Verifica se o identificador aparece como sequência isolada de dígitos no e-mail."""
    if not email or not identifier or len(identifier) < min_len:
        return False
    return bool(re.search(rf"(?<!\d){re.escape(identifier)}(?!\d)", email.strip()))


def extract_long_digit_sequences(text: str, min_len: int = 5) -> list[str]:
    """Extrai todas as sequências isoladas de dígitos com tamanho >= min_len."""
    if not text:
        return []
    return re.findall(rf"\d{{{min_len},}}", text)


def string_bigrams(token: str) -> set[str]:
    """Extrai bigramas (2-gramas) de um token para indexação rápida sem perda."""
    if not token:
        return set()
    if len(token) < 2:
        return {token}
    return {token[i : i + 2] for i in range(len(token) - 1)}


def identifier_distance(id_a: str, id_b: str, expected_len: int = 9) -> int | None:
    """Calcula distância Damerau-Levenshtein quando ambos os IDs têm comprimento compatível."""
    if not id_a or not id_b:
        return None
    min_l = max(4, expected_len - 2)
    max_l = expected_len + 2
    if not (min_l <= len(id_a) <= max_l and min_l <= len(id_b) <= max_l):
        return None
    return int(distance.DamerauLevenshtein.distance(id_a, id_b))


def classify_identifier_error(
    target_id: str, candidate_id: str, expected_len: int = 9
) -> str:
    """Classifica o tipo de divergência entre o identificador principal e o candidato."""
    if not target_id and not candidate_id:
        return "AMBOS_VAZIOS"
    if not target_id:
        return "ID_PRINCIPAL_VAZIO"
    if candidate_id == target_id:
        return "IDENTIFICADOR_JA_CORRETO"
    if not candidate_id:
        return "ID_CANDIDATA_VAZIO"
    if len(candidate_id) == 11 and expected_len != 11:
        return "PROVAVEL_CPF"
    if len(candidate_id) == 12 and candidate_id.startswith("0") and expected_len != 12:
        return "PROVAVEL_CPF_COM_DIGITO_EXTRA"
    dist = identifier_distance(target_id, candidate_id, expected_len)
    if dist == 1:
        return "ERRO_1_DIGITO"
    if dist == 2:
        return "ERRO_2_DIGITOS_OU_INVERSAO"
    if len(candidate_id) == expected_len:
        return "OUTRO_ID_MESMO_TAMANHO"
    return "FORMATO_INVALIDO"


def token_matches(t1: str, t2: str, min_ratio: int = 85) -> bool:
    """Compara dois tokens aceitando igualdade ou pequeno erro de digitação."""
    if not t1 or not t2:
        return False
    if t1 == t2:
        return True
    if len(t1) >= 4 and len(t2) >= 4:
        return fuzz.ratio(t1, t2) >= min_ratio
    return False


def names_compatible_no_conflict(
    full_toks: Sequence[str], short_toks: Sequence[str], min_ratio: int = 85
) -> tuple[bool, list[str]]:
    """Garante que todo token do nome menor casa com algum token do nome completo."""
    if not short_toks or not full_toks:
        return False, []
    matched_full: list[str] = []
    for s_tok in short_toks:
        found = next((f_tok for f_tok in full_toks if token_matches(s_tok, f_tok, min_ratio)), None)
        if found is None:
            return False, []
        matched_full.append(found)
    return True, matched_full
