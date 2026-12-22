"""Mapeamento de colunas por sinonimos (coalescencia segura) e UNION posicional."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import pandas as pd

from support_utils.core.text import normalize_col_label

from .models import PositionalUnionPlan

COMMON_SYNONYM_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("NOME", ("nome", "nome completo", "nome_completo", "aluno", "nome do aluno", "participante")),
    ("MATRICULA", ("matricula", "matrícula", "ra", "n da matricula", "no da matricula")),
    ("EMAIL", ("email", "e-mail", "endereco de e-mail", "endereço de e-mail")),
    ("ORIGEM", ("origem", "arquivo_origem", "arquivo origem")),
)


class ColumnMapper:
    """Padroniza cabecalhos e coalesce colunas sinonimas sem gerar colunas duplicadas."""

    def __init__(self, column_mapping: Mapping[str, Sequence[str]] | None = None) -> None:
        self._synonym_to_target: dict[str, str] = {}
        self._canonical_names: dict[str, str] = {}
        if column_mapping:
            for target_col, synonyms in column_mapping.items():
                canonical = str(target_col).strip().upper()
                norm_target = normalize_col_label(canonical)
                self._canonical_names[norm_target] = canonical
                self._synonym_to_target[norm_target] = canonical
                for syn in synonyms:
                    norm_syn = normalize_col_label(syn)
                    if norm_syn:
                        self._synonym_to_target[norm_syn] = canonical

    def map_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Retorna novo DataFrame com colunas padronizadas e duplicatas coalescidas."""
        grouped: dict[str, list[pd.Series]] = {}
        for idx, raw_col in enumerate(df.columns):
            stripped = str(raw_col).strip().upper()
            norm = normalize_col_label(stripped)
            target = self._synonym_to_target.get(norm, stripped)
            grouped.setdefault(target, []).append(df.iloc[:, idx])

        result_cols: dict[str, pd.Series] = {}
        for col_name, series_list in grouped.items():
            if len(series_list) == 1:
                result_cols[col_name] = series_list[0].fillna("").astype(str)
            else:
                merged = series_list[0].fillna("").astype(str).copy()
                empty_mask = merged.str.strip() == ""
                for extra in series_list[1:]:
                    extra_str = extra.fillna("").astype(str)
                    fill_mask = empty_mask & (extra_str.str.strip() != "")
                    merged = merged.where(~fill_mask, extra_str)
                    empty_mask = merged.str.strip() == ""
                result_cols[col_name] = merged

        return pd.DataFrame(result_cols, index=df.index)


def _slice_table_by_plan(
    fname: str,
    df: pd.DataFrame,
    final_cols: Sequence[str],
    selected_cols: Sequence[str | None],
    include_origin: bool,
) -> pd.DataFrame:
    col_lookup = {str(c): idx for idx, c in enumerate(df.columns)}
    norm_lookup = {normalize_col_label(c): idx for idx, c in enumerate(df.columns)}
    out_data: dict[str, pd.Series] = {}

    for final_name, src_name in zip(final_cols, selected_cols, strict=True):
        if src_name is None or not str(src_name).strip():
            out_data[final_name] = pd.Series([""] * len(df), index=df.index, dtype=str)
            continue
        src_idx = col_lookup.get(src_name, norm_lookup.get(normalize_col_label(src_name)))
        if src_idx is None:
            raise KeyError(
                f"A coluna '{src_name}' selecionada para '{fname}' nao existe no arquivo. "
                f"Colunas disponiveis: {list(df.columns)}"
            )
        out_data[final_name] = df.iloc[:, src_idx].fillna("").astype(str)

    frame = pd.DataFrame(out_data, index=df.index)
    if include_origin:
        origin_col = next((c for c in frame.columns if normalize_col_label(c) == "origem"), None)
        if origin_col is not None:
            cleaned = frame[origin_col].replace(r"^\s*$", "", regex=True)
            frame[origin_col] = cleaned.where(cleaned != "", fname)
        else:
            frame["ORIGEM"] = fname
    return frame


def apply_positional_union(
    tables_by_file: Mapping[str, pd.DataFrame],
    plan: PositionalUnionPlan,
    include_origin: bool = True,
) -> pd.DataFrame:
    """Executa UNION vertical estritamente posicional (estilo PowerBI)."""
    plan.validate()
    if not tables_by_file:
        return pd.DataFrame(columns=list(plan.final_columns))

    final_cols = [c.strip() for c in plan.final_columns]
    frames: list[pd.DataFrame] = []
    for fname, df in tables_by_file.items():
        if fname not in plan.file_bindings:
            raise KeyError(
                f"O arquivo '{fname}' nao possui mapeamento posicional definido no plano de UNION."
            )
        frames.append(_slice_table_by_plan(fname, df, final_cols, plan.file_bindings[fname], include_origin))
    return pd.concat(frames, ignore_index=True)


def _canonical_group(col_name: str) -> str:
    norm = normalize_col_label(col_name)
    for canonical, aliases in COMMON_SYNONYM_GROUPS:
        if norm == normalize_col_label(canonical) or any(
            norm == normalize_col_label(alias) for alias in aliases
        ):
            return canonical
    return norm.upper() if norm else col_name.strip().upper()


def suggest_positional_union(headers_by_file: Mapping[str, Sequence[str]]) -> PositionalUnionPlan:
    """Sugere automaticamente um alinhamento posicional inicial com base em cabecalhos parecidos."""
    if not headers_by_file:
        return PositionalUnionPlan(final_columns=(), file_bindings={})

    ordered_groups: list[str] = []
    seen_groups: set[str] = set()
    file_group_maps: dict[str, dict[str, str]] = {}

    for fname, headers in headers_by_file.items():
        gmap: dict[str, str] = {}
        for col in headers:
            grp = _canonical_group(col)
            if grp not in gmap:
                gmap[grp] = col
            if grp not in seen_groups:
                seen_groups.add(grp)
                ordered_groups.append(grp)
        file_group_maps[fname] = gmap

    bindings: dict[str, tuple[str | None, ...]] = {
        fname: tuple(file_group_maps[fname].get(grp) for grp in ordered_groups) for fname in headers_by_file
    }
    return PositionalUnionPlan(final_columns=tuple(ordered_groups), file_bindings=bindings)
