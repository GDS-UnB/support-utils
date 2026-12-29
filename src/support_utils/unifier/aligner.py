"""Alinhamento inteligente multi-sinal de colunas (Schema Matching 1-para-1, OCP/DIP)."""

from __future__ import annotations

import json
import math
import re
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

import pandas as pd
from rapidfuzz.distance import JaroWinkler

from support_utils.core.text import normalize_col_label, strip_accents

if TYPE_CHECKING:
    from .models import PositionalUnionPlan

_STOPWORDS: frozenset[str] = frozenset(
    {"de", "da", "do", "dos", "das", "para", "com", "em", "no", "na", "e", "o", "a"}
)
_VOWELS: frozenset[str] = frozenset("aeiou")
_BUCKETS: tuple[str, ...] = ("email", "date", "code_digits", "numeric", "person_text", "short_text")

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DATE_RE = re.compile(r"^\d{1,4}[/\-.]\d{1,2}[/\-.]\d{1,4}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?$")
_CODE_DIGITS_RE = re.compile(r"^[\d.\-/\s()]+$")
_NUMERIC_RE = re.compile(r"^[+-]?(?:\d{1,3}(?:\.\d{3})*|\d+)(?:[.,]\d+)?%?$")
_WORD_LETTERS_RE = re.compile(r"^[a-zA-Z\u00C0-\u024F\s'\-]+$")
_CAMEL_SPLIT_RE = re.compile(r"([a-z0-9])([A-Z])")
_RAW_TOKEN_RE = re.compile(r"[A-Za-z0-9\u00C0-\u024F]+\.?")


@dataclass(frozen=True)
class _HeaderToken:
    text: str
    is_abbrev: bool


@dataclass(frozen=True)
class ColumnProfile:
    """Perfil estatistico resumido de uma coluna para matching baseado em conteudo."""

    sample_count: int
    dist: dict[str, float]
    dominant_type: str
    dominant_ratio: float
    median_digit_len: float
    norm_values: frozenset[str]


class ColumnAligner(Protocol):
    """Contrato extensivel (Strategy) para alinhar cabecalhos de multiplas tabelas."""

    def align(
        self,
        headers_by_file: Mapping[str, Sequence[str]],
        samples_by_file: Mapping[str, pd.DataFrame] | None = None,
    ) -> object: ...


def load_aliases_from_json(path: Path) -> dict[str, str]:
    """Carrega aliases declarativos externos {CANONICO: [alias1, ...]} sem hard-code."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("O arquivo de aliases deve conter um objeto JSON {CANONICO: [aliases]}.")
    alias_map: dict[str, str] = {}
    for canonical, aliases in raw.items():
        canon_clean = normalize_col_label(canonical).upper()
        if not canon_clean:
            continue
        alias_map[normalize_col_label(canon_clean)] = canon_clean
        if isinstance(aliases, list):
            for item in aliases:
                norm_item = normalize_col_label(item)
                if norm_item:
                    alias_map[norm_item] = canon_clean
    return alias_map


def _tokenize_header(raw: str) -> list[_HeaderToken]:
    separated = _CAMEL_SPLIT_RE.sub(r"\1 \2", str(raw or "").strip())
    separated = separated.replace("_", " ").replace("-", " ")
    raw_tokens = _RAW_TOKEN_RE.findall(separated)
    tokens: list[_HeaderToken] = []
    for tok in raw_tokens:
        is_abbrev = tok.endswith(".")
        cleaned = strip_accents(tok.rstrip(".")).lower()
        if cleaned:
            tokens.append(_HeaderToken(text=cleaned, is_abbrev=is_abbrev))
    filtered = [t for t in tokens if t.text not in _STOPWORDS]
    return filtered if filtered else tokens


def _numeric_tokens(tokens: Sequence[_HeaderToken]) -> frozenset[str]:
    return frozenset(t.text for t in tokens if any(ch.isdigit() for ch in t.text))


def _has_numeric_token_conflict(toks_a: Sequence[_HeaderToken], toks_b: Sequence[_HeaderToken]) -> bool:
    num_a = _numeric_tokens(toks_a)
    num_b = _numeric_tokens(toks_b)
    return bool(num_a and num_b and num_a != num_b)


def _is_consonantal_contraction(short_tok: _HeaderToken, long_tok: _HeaderToken) -> bool:
    s, lng = short_tok.text, long_tok.text
    if not (2 <= len(s) <= 5) or len(lng) < len(s) + 2:
        return False
    if s[0] != lng[0]:
        return False
    vowel_ratio = sum(1 for ch in s if ch in _VOWELS) / len(s)
    if not short_tok.is_abbrev and vowel_ratio > 0.35:
        return False
    it = iter(lng)
    return all(ch in it for ch in s)


def _token_similarity(tok_a: _HeaderToken, tok_b: _HeaderToken) -> float:
    if tok_a.text == tok_b.text:
        return 1.0
    short_t, long_t = (tok_a, tok_b) if len(tok_a.text) <= len(tok_b.text) else (tok_b, tok_a)
    s, lng = short_t.text, long_t.text
    min_prefix_len = 2 if short_t.is_abbrev else 3
    if len(s) >= min_prefix_len and lng.startswith(s):
        return 0.90 if short_t.is_abbrev else 0.86
    if _is_consonantal_contraction(short_t, long_t):
        return 0.84
    jw = float(JaroWinkler.normalized_similarity(s, lng))
    return jw if jw >= 0.82 else 0.0


def _best_token_scores(src: Sequence[_HeaderToken], dst: Sequence[_HeaderToken]) -> list[float]:
    return [max((_token_similarity(s, d) for d in dst), default=0.0) for s in src]


def lexical_header_similarity(
    raw_a: str,
    raw_b: str,
    alias_map: Mapping[str, str] | None = None,
) -> float:
    """Calcula similaridade lexica e de abreviacao sem listas hard-coded."""
    norm_a = normalize_col_label(raw_a)
    norm_b = normalize_col_label(raw_b)
    if not norm_a or not norm_b:
        return 0.0
    if norm_a == norm_b:
        return 1.0
    if alias_map:
        canon_a = alias_map.get(norm_a)
        canon_b = alias_map.get(norm_b)
        if canon_a and canon_a == canon_b:
            return 0.98

    toks_a = _tokenize_header(raw_a)
    toks_b = _tokenize_header(raw_b)
    if not toks_a or not toks_b:
        return 0.0
    if _has_numeric_token_conflict(toks_a, toks_b):
        return min(0.35, float(JaroWinkler.normalized_similarity(norm_a, norm_b)) * 0.4)

    small, large = (toks_a, toks_b) if len(toks_a) <= len(toks_b) else (toks_b, toks_a)
    scores_small = _best_token_scores(small, large)
    scores_large = _best_token_scores(large, small)
    min_small = min(scores_small)
    avg_small = sum(scores_small) / len(scores_small)
    avg_large = sum(scores_large) / len(scores_large)

    if min_small >= 0.80:
        return max(0.65 * avg_small + 0.35 * avg_large, 0.88 * avg_small)
    return 0.5 * avg_small + 0.5 * avg_large


def _classify_cell(val: str) -> tuple[str, int]:
    if _EMAIL_RE.match(val):
        return "email", 0
    if _DATE_RE.match(val):
        return "date", 0
    digits_only = re.sub(r"\D", "", val)
    if "," not in val and _CODE_DIGITS_RE.match(val) and len(digits_only) >= 4:
        return "code_digits", len(digits_only)
    if _NUMERIC_RE.match(val):
        return "numeric", 0
    if _WORD_LETTERS_RE.match(val) and len(val.split()) >= 2:
        return "person_text", 0
    return "short_text", 0


def _normalize_sample_value(val: str, bucket: str) -> str:
    if bucket == "code_digits":
        return re.sub(r"\D", "", val)
    if bucket == "email":
        return val.strip().lower()
    return normalize_col_label(val)


def extract_column_profile(series: pd.Series, max_samples: int = 100) -> ColumnProfile:
    """Extrai perfil estrutural e conjunto normalizado de amostra para uma coluna."""
    counts = {b: 0 for b in _BUCKETS}
    digit_lens: list[int] = []
    norm_vals: set[str] = set()
    sampled = 0

    for raw in series:
        if raw is None or pd.isna(raw):
            continue
        text = str(raw).strip()
        if not text:
            continue
        bucket, d_len = _classify_cell(text)
        counts[bucket] += 1
        if d_len > 0:
            digit_lens.append(d_len)
        norm_vals.add(_normalize_sample_value(text, bucket))
        sampled += 1
        if sampled >= max_samples:
            break

    if sampled == 0:
        return ColumnProfile(
            sample_count=0,
            dist={b: 0.0 for b in _BUCKETS},
            dominant_type="empty",
            dominant_ratio=0.0,
            median_digit_len=0.0,
            norm_values=frozenset(),
        )

    dist = {b: counts[b] / sampled for b in _BUCKETS}
    dominant_type = max(_BUCKETS, key=lambda b: dist[b])
    median_len = float(statistics.median(digit_lens)) if digit_lens else 0.0
    return ColumnProfile(
        sample_count=sampled,
        dist=dist,
        dominant_type=dominant_type,
        dominant_ratio=dist[dominant_type],
        median_digit_len=median_len,
        norm_values=frozenset(norm_vals),
    )


def _merge_profiles(profiles: Sequence[ColumnProfile]) -> ColumnProfile:
    non_empty = [p for p in profiles if p.sample_count > 0]
    if not non_empty:
        return ColumnProfile(0, {b: 0.0 for b in _BUCKETS}, "empty", 0.0, 0.0, frozenset())
    total = sum(p.sample_count for p in non_empty)
    dist = {b: sum(p.dist[b] * p.sample_count for p in non_empty) / total for b in _BUCKETS}
    dominant_type = max(_BUCKETS, key=lambda b: dist[b])
    digit_lens = [p.median_digit_len for p in non_empty if p.median_digit_len > 0.0]
    median_len = float(statistics.median(digit_lens)) if digit_lens else 0.0
    merged_vals: set[str] = set()
    for p in non_empty:
        merged_vals.update(p.norm_values)
    return ColumnProfile(
        sample_count=total,
        dist=dist,
        dominant_type=dominant_type,
        dominant_ratio=dist[dominant_type],
        median_digit_len=median_len,
        norm_values=frozenset(merged_vals),
    )


def _is_incompatible_types(type_a: str, type_b: str) -> bool:
    if type_a == type_b:
        return False
    if "email" in (type_a, type_b) or "date" in (type_a, type_b):
        return True
    num_types = {"code_digits", "numeric"}
    text_types = {"person_text", "short_text"}
    return (type_a in num_types and type_b in text_types) or (type_a in text_types and type_b in num_types)


def _is_high_entropy_overlap(prof_a: ColumnProfile, prof_b: ColumnProfile, shared: int) -> bool:
    if shared < 2:
        return False
    high_entropy = {"email", "person_text"}
    if prof_a.dominant_type in high_entropy and prof_b.dominant_type in high_entropy:
        return True
    return (
        prof_a.dominant_type == "code_digits"
        and prof_b.dominant_type == "code_digits"
        and prof_a.median_digit_len >= 6.0
        and prof_b.median_digit_len >= 6.0
    )


def data_profile_similarity(
    prof_a: ColumnProfile,
    prof_b: ColumnProfile,
) -> tuple[float, bool, float, bool]:
    """Retorna (similaridade_perfil, mismatch_forte, overlap, overlap_alta_entropia)."""
    if prof_a.sample_count == 0 or prof_b.sample_count == 0:
        return 0.5, False, 0.0, False

    dist_sim = max(0.0, 1.0 - 0.5 * sum(abs(prof_a.dist[b] - prof_b.dist[b]) for b in _BUCKETS))
    if prof_a.dominant_type == "code_digits" and prof_b.dominant_type == "code_digits":
        len_diff = abs(prof_a.median_digit_len - prof_b.median_digit_len)
        if len_diff <= 1.0:
            dist_sim = min(1.0, dist_sim + 0.15)
        elif len_diff >= 3.0:
            dist_sim *= 0.4

    strong_mismatch = (
        prof_a.dominant_ratio >= 0.75
        and prof_b.dominant_ratio >= 0.75
        and _is_incompatible_types(prof_a.dominant_type, prof_b.dominant_type)
    )
    shared = len(prof_a.norm_values & prof_b.norm_values)
    denom = min(len(prof_a.norm_values), len(prof_b.norm_values))
    overlap = (shared / denom) if denom > 0 else 0.0
    high_ent = _is_high_entropy_overlap(prof_a, prof_b, shared)
    return dist_sim, strong_mismatch, overlap, high_ent


def _combined_score(
    lex: float,
    pos_sim: float,
    col_profile: ColumnProfile | None,
    group_profile: ColumnProfile | None,
) -> float:
    has_samples = (
        col_profile is not None
        and group_profile is not None
        and col_profile.sample_count > 0
        and group_profile.sample_count > 0
    )
    if not has_samples:
        score = 0.90 * lex + 0.10 * pos_sim
        return lex if lex < 0.65 else score

    if col_profile is None or group_profile is None:
        return lex
    prof_sim, strong_mismatch, overlap, high_ent = data_profile_similarity(col_profile, group_profile)
    if strong_mismatch:
        return min(0.40, lex * 0.40)

    base = 0.60 * lex + 0.30 * prof_sim + 0.10 * pos_sim
    promoted = False
    score = base
    if high_ent and overlap >= 0.25:
        score = max(score, 0.72 + 0.20 * overlap)
        promoted = True
    if (
        col_profile.dominant_type == "email"
        and group_profile.dominant_type == "email"
        and col_profile.dominant_ratio >= 0.80
        and group_profile.dominant_ratio >= 0.80
    ):
        score = max(score, 0.75)
        promoted = True
    if lex < 0.45 and not promoted:
        return min(score, 0.50)
    return score


def _hungarian_find_next_col(
    i0: int,
    n_cols: int,
    cost: list[list[float]],
    u: list[float],
    v: list[float],
    minv: list[float],
    used: list[bool],
    way: list[int],
    col_zero: int,
) -> tuple[float, int]:
    delta = math.inf
    j1 = 0
    for j in range(1, n_cols + 1):
        if used[j]:
            continue
        cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
        if cur < minv[j]:
            minv[j] = cur
            way[j] = col_zero
        if minv[j] < delta:
            delta = minv[j]
            j1 = j
    return delta, j1


def _hungarian_update_potentials(
    n_cols: int,
    delta: float,
    p: list[int],
    u: list[float],
    v: list[float],
    minv: list[float],
    used: list[bool],
) -> None:
    for j in range(n_cols + 1):
        if used[j]:
            u[p[j]] += delta
            v[j] -= delta
        else:
            minv[j] -= delta


def _hungarian_augment(
    row_idx: int,
    n_cols: int,
    cost: list[list[float]],
    u: list[float],
    v: list[float],
    p: list[int],
    way: list[int],
) -> None:
    p[0] = row_idx
    col_zero = 0
    minv = [math.inf] * (n_cols + 1)
    used = [False] * (n_cols + 1)
    while True:
        used[col_zero] = True
        delta, j1 = _hungarian_find_next_col(p[col_zero], n_cols, cost, u, v, minv, used, way, col_zero)
        _hungarian_update_potentials(n_cols, delta, p, u, v, minv, used)
        col_zero = j1
        if p[col_zero] == 0:
            break
    while col_zero != 0:
        j1 = way[col_zero]
        p[col_zero] = p[j1]
        col_zero = j1


def hungarian_max_assignment(weights: Sequence[Sequence[float]]) -> list[tuple[int, int]]:
    """Resolve atribuicao otima 1-para-1 de peso maximo (Algoritmo Hungaro puro)."""
    n_rows = len(weights)
    if n_rows == 0:
        return []
    n_cols = len(weights[0])
    if n_cols == 0:
        return []

    transposed = n_rows > n_cols
    mat = [[weights[r][c] for r in range(n_rows)] for c in range(n_cols)] if transposed else weights
    rows, cols = len(mat), len(mat[0])
    max_w = max((val for r in mat for val in r), default=0.0)
    cost = [[max_w - val for val in r] for r in mat]

    u = [0.0] * (rows + 1)
    v = [0.0] * (cols + 1)
    p = [0] * (cols + 1)
    way = [0] * (cols + 1)
    for i in range(1, rows + 1):
        _hungarian_augment(i, cols, cost, u, v, p, way)

    pairs: list[tuple[int, int]] = []
    for j in range(1, cols + 1):
        if p[j] == 0:
            continue
        r_idx, c_idx = p[j] - 1, j - 1
        pairs.append((c_idx, r_idx) if transposed else (r_idx, c_idx))
    return pairs


@dataclass
class _ColumnGroup:
    headers: list[str]
    profiles: list[ColumnProfile]
    positions: list[float]

    def merged_profile(self) -> ColumnProfile | None:
        return _merge_profiles(self.profiles) if self.profiles else None

    def mean_position(self) -> float:
        return sum(self.positions) / len(self.positions) if self.positions else 0.0


def _is_abbreviated_against(header: str, other_headers: Sequence[str]) -> bool:
    if header.strip().endswith("."):
        return True
    toks = _tokenize_header(header)
    if not toks:
        return False
    for other in other_headers:
        if other == header:
            continue
        other_toks = _tokenize_header(other)
        if len(toks) == len(other_toks) and any(
            (len(a.text) < len(b.text)) and (b.text.startswith(a.text) or _is_consonantal_contraction(a, b))
            for a, b in zip(toks, other_toks, strict=True)
        ):
            return True
    return False


def _choose_group_name(headers: Sequence[str], alias_map: Mapping[str, str] | None) -> str:
    if alias_map:
        for h in headers:
            canon = alias_map.get(normalize_col_label(h))
            if canon:
                return canon
    candidates = [h for h in headers if not _is_abbreviated_against(h, headers)]
    chosen = candidates[0] if candidates else headers[0]
    norm = normalize_col_label(chosen).upper()
    return norm if norm else chosen.strip().upper()


def _deduplicate_final_names(names: Sequence[str]) -> tuple[str, ...]:
    seen: dict[str, int] = {}
    unique: list[str] = []
    for name in names:
        key = name.upper()
        count = seen.get(key, 0) + 1
        seen[key] = count
        unique.append(name if count == 1 else f"{name}_{count}")
    return tuple(unique)


class HybridSchemaAligner:
    """Alinha colunas via similaridade lexica + perfil de dados + overlap + Hungaro 1-para-1."""

    def __init__(
        self,
        threshold: float = 0.62,
        max_samples: int = 100,
        alias_map: Mapping[str, str] | None = None,
    ) -> None:
        self._threshold = threshold
        self._max_samples = max_samples
        self._alias_map = dict(alias_map) if alias_map else None

    def _column_to_group_score(
        self,
        col_name: str,
        col_pos_norm: float,
        col_prof: ColumnProfile | None,
        group: _ColumnGroup,
    ) -> float:
        lex = max(
            (lexical_header_similarity(col_name, gh, self._alias_map) for gh in group.headers),
            default=0.0,
        )
        pos_sim = max(0.0, 1.0 - abs(col_pos_norm - group.mean_position()))
        grp_prof = group.merged_profile()
        return _combined_score(lex, pos_sim, col_prof, grp_prof)

    def _extract_file_profiles(
        self,
        fname: str,
        headers: Sequence[str],
        samples_by_file: Mapping[str, pd.DataFrame] | None,
    ) -> list[ColumnProfile | None]:
        if not samples_by_file or fname not in samples_by_file:
            return [None] * len(headers)
        df = samples_by_file[fname]
        profiles: list[ColumnProfile | None] = []
        for idx, col in enumerate(headers):
            if col in df.columns:
                profiles.append(extract_column_profile(df[col], max_samples=self._max_samples))
            elif idx < len(df.columns):
                profiles.append(extract_column_profile(df.iloc[:, idx], max_samples=self._max_samples))
            else:
                profiles.append(None)
        return profiles

    @staticmethod
    def _append_new_group(
        groups: list[_ColumnGroup],
        col: str,
        prof: ColumnProfile | None,
        pos_norm: float,
    ) -> int:
        prof_list: list[ColumnProfile] = [prof] if prof is not None else []
        groups.append(_ColumnGroup(headers=[col], profiles=prof_list, positions=[pos_norm]))
        return len(groups) - 1

    def _init_groups(
        self,
        headers: Sequence[str],
        profiles: Sequence[ColumnProfile | None],
        groups: list[_ColumnGroup],
    ) -> dict[int, str]:
        denom = max(len(headers) - 1, 1)
        file_map: dict[int, str] = {}
        for idx, col in enumerate(headers):
            grp_idx = self._append_new_group(groups, col, profiles[idx], idx / denom)
            file_map[grp_idx] = col
        return file_map

    def _match_file_to_groups(
        self,
        headers: Sequence[str],
        profiles: Sequence[ColumnProfile | None],
        groups: list[_ColumnGroup],
    ) -> dict[int, str]:
        denom = max(len(headers) - 1, 1)
        weights = [
            [self._column_to_group_score(col, idx / denom, profiles[idx], grp) for grp in groups]
            for idx, col in enumerate(headers)
        ]
        file_map: dict[int, str] = {}
        matched_cols: set[int] = set()
        for col_idx, grp_idx in hungarian_max_assignment(weights):
            if weights[col_idx][grp_idx] < self._threshold:
                continue
            col = headers[col_idx]
            groups[grp_idx].headers.append(col)
            prof = profiles[col_idx]
            if prof is not None:
                groups[grp_idx].profiles.append(prof)
            groups[grp_idx].positions.append(col_idx / denom)
            file_map[grp_idx] = col
            matched_cols.add(col_idx)

        for col_idx, col in enumerate(headers):
            if col_idx not in matched_cols:
                grp_idx = self._append_new_group(groups, col, profiles[col_idx], col_idx / denom)
                file_map[grp_idx] = col
        return file_map

    def align(
        self,
        headers_by_file: Mapping[str, Sequence[str]],
        samples_by_file: Mapping[str, pd.DataFrame] | None = None,
    ) -> PositionalUnionPlan:
        from .models import PositionalUnionPlan

        if not headers_by_file:
            return PositionalUnionPlan(final_columns=(), file_bindings={})

        groups: list[_ColumnGroup] = []
        bindings_idx: dict[str, dict[int, str]] = {}

        for fname, headers in headers_by_file.items():
            profiles = self._extract_file_profiles(fname, headers, samples_by_file)
            if not groups:
                bindings_idx[fname] = self._init_groups(headers, profiles, groups)
            else:
                bindings_idx[fname] = self._match_file_to_groups(headers, profiles, groups)

        raw_names = [_choose_group_name(grp.headers, self._alias_map) for grp in groups]
        final_names = _deduplicate_final_names(raw_names)
        num_groups = len(groups)
        file_bindings = {
            fname: tuple(bindings_idx[fname].get(gi) for gi in range(num_groups)) for fname in headers_by_file
        }
        return PositionalUnionPlan(final_columns=final_names, file_bindings=file_bindings)
