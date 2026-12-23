"""Funcoes puras de normalizacao textual, limpeza numerica e metricas de similaridade."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Protocol

from rapidfuzz import distance, fuzz

from support_utils.core.text import (
    GENERIC_SURNAMES,
    PARTICLES,
    clean_digits,
    normalize_col_label,
    normalize_name,
    parse_float,
    significant_tokens,
    strip_accents,
)


class StringSimilarityBackend(Protocol):
    """Contrato Strategy/DIP para substituir o motor de similaridade textual (ex.: RapidFuzz)."""

    def ratio(self, a: str, b: str) -> float: ...

    def token_sort_ratio(self, a: str, b: str) -> float: ...

    def damerau_levenshtein_distance(self, a: str, b: str) -> int: ...


class RapidFuzzBackend:
    """Adaptador padrao baseado em RapidFuzz."""

    def ratio(self, a: str, b: str) -> float:
        return float(fuzz.ratio(a, b))

    def token_sort_ratio(self, a: str, b: str) -> float:
        return float(fuzz.token_sort_ratio(a, b))

    def damerau_levenshtein_distance(self, a: str, b: str) -> int:
        return int(distance.DamerauLevenshtein.distance(a, b))


_DEFAULT_BACKEND: StringSimilarityBackend = RapidFuzzBackend()


def get_default_similarity_backend() -> StringSimilarityBackend:
    """Retorna o backend de similaridade textual ativo."""
    return _DEFAULT_BACKEND


def set_default_similarity_backend(backend: StringSimilarityBackend) -> None:
    """Permite trocar globalmente o backend de similaridade textual (OCP/DIP)."""
    global _DEFAULT_BACKEND
    _DEFAULT_BACKEND = backend


def email_local_alpha(email: str) -> str:
    """Extrai a parte local do e-mail normalizada com apenas letras ASCII [a-z]."""
    if not email:
        return ""
    local = email.strip().lower().split("@", 1)[0]
    local = strip_accents(local)
    return re.sub(r"[^a-z]", "", local)


def email_domain(email: str) -> str:
    """Extrai o dominio do e-mail em minusculo."""
    if not email or "@" not in email:
        return ""
    return email.strip().lower().split("@", 1)[1]


def is_institutional_domain(domain: str, institutional_domains: Sequence[str]) -> bool:
    """Verifica se o dominio pertence a um dos dominios institucionais configurados."""
    if not domain:
        return False
    dom_low = domain.lower()
    for base in institutional_domains:
        b = base.strip().lower().lstrip(".")
        if b and (dom_low == b or dom_low.endswith(f".{b}")):
            return True
    return False


def email_contains_identifier(email: str, identifier: str, min_len: int = 5) -> bool:
    """Verifica se o identificador aparece como sequencia isolada de digitos no e-mail."""
    if not email or not identifier or len(identifier) < min_len:
        return False
    text = email.strip()
    start = text.find(identifier)
    while start != -1:
        end = start + len(identifier)
        before_ok = start == 0 or not text[start - 1].isdigit()
        after_ok = end == len(text) or not text[end].isdigit()
        if before_ok and after_ok:
            return True
        start = text.find(identifier, start + 1)
    return False


_LONG_DIGIT_RE = re.compile(r"\d{5,}")


def extract_long_digit_sequences(text: str, min_len: int = 5) -> list[str]:
    """Extrai todas as sequencias isoladas de digitos com tamanho >= min_len."""
    if not text:
        return []
    if min_len == 5:
        return _LONG_DIGIT_RE.findall(text)
    return re.findall(rf"\d{{{min_len},}}", text)


def string_bigrams(token: str) -> set[str]:
    """Extrai bigramas (2-gramas) de um token para indexacao rapida sem perda."""
    if not token:
        return set()
    if len(token) < 2:
        return {token}
    return {token[i : i + 2] for i in range(len(token) - 1)}


def identifier_distance(
    id_a: str,
    id_b: str,
    expected_len: int = 9,
    backend: StringSimilarityBackend | None = None,
) -> int | None:
    """Calcula distancia Damerau-Levenshtein quando ambos os IDs tem comprimento compativel."""
    if not id_a or not id_b:
        return None
    min_l = max(4, expected_len - 2)
    max_l = expected_len + 2
    if not (min_l <= len(id_a) <= max_l and min_l <= len(id_b) <= max_l):
        return None
    sim = backend or _DEFAULT_BACKEND
    return int(sim.damerau_levenshtein_distance(id_a, id_b))


def classify_identifier_error(target_id: str, candidate_id: str, expected_len: int = 9) -> str:
    """Classifica o tipo de divergencia entre o identificador principal e o candidato."""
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


def token_matches(
    t1: str,
    t2: str,
    min_ratio: int = 85,
    backend: StringSimilarityBackend | None = None,
) -> bool:
    """Compara dois tokens aceitando igualdade ou pequeno erro de digitacao."""
    if not t1 or not t2:
        return False
    if t1 == t2:
        return True
    if len(t1) >= 4 and len(t2) >= 4:
        sim = backend or _DEFAULT_BACKEND
        return sim.ratio(t1, t2) >= min_ratio
    return False


def names_compatible_no_conflict(
    full_toks: Sequence[str],
    short_toks: Sequence[str],
    min_ratio: int = 85,
    backend: StringSimilarityBackend | None = None,
) -> tuple[bool, list[str]]:
    """Garante que todo token do nome menor casa com algum token do nome completo."""
    if not short_toks or not full_toks:
        return False, []
    matched_full: list[str] = []
    for s_tok in short_toks:
        found = next(
            (f_tok for f_tok in full_toks if token_matches(s_tok, f_tok, min_ratio, backend=backend)),
            None,
        )
        if found is None:
            return False, []
        matched_full.append(found)
    return True, matched_full


__all__ = [
    "GENERIC_SURNAMES",
    "PARTICLES",
    "RapidFuzzBackend",
    "StringSimilarityBackend",
    "classify_identifier_error",
    "clean_digits",
    "email_contains_identifier",
    "email_domain",
    "email_local_alpha",
    "extract_long_digit_sequences",
    "get_default_similarity_backend",
    "identifier_distance",
    "is_institutional_domain",
    "names_compatible_no_conflict",
    "normalize_col_label",
    "normalize_name",
    "parse_float",
    "set_default_similarity_backend",
    "significant_tokens",
    "string_bigrams",
    "strip_accents",
    "token_matches",
]
