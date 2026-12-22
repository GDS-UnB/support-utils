"""Estrategias de deduplicacao auditavel para bases unificadas (Strategy OCP)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, Protocol

import pandas as pd

from support_utils.core.text import normalize_col_label


class DeduplicationStrategy(Protocol):
    """Separa registros unicos e duplicados."""

    def apply(self, df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]: ...


class NoDeduplication:
    """Mantem todas as linhas sem remocao."""

    def apply(self, df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
        return df, pd.DataFrame()


class KeyDeduplication:
    """Remove linhas duplicadas com base em chaves configuradas (case-insensitive)."""

    def __init__(
        self,
        keys: Sequence[str],
        keep: Literal["first", "last"] = "first",
    ) -> None:
        self._keys = tuple(keys)
        self._keep: Literal["first", "last"] = keep

    def apply(self, df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
        if df.empty or not self._keys:
            return df, pd.DataFrame()

        norm_map = {normalize_col_label(col): str(col) for col in df.columns}
        resolved_cols: list[str] = []
        for k in self._keys:
            actual = norm_map.get(normalize_col_label(k))
            if actual is not None and actual not in resolved_cols:
                resolved_cols.append(actual)
        if not resolved_cols:
            return df, pd.DataFrame()

        key_frame = df[resolved_cols].apply(lambda col: col.fillna("").astype(str).str.strip().str.upper())
        dup_mask = key_frame.duplicated(keep=self._keep)
        if not dup_mask.any():
            return df, pd.DataFrame()

        unique_df = df[~dup_mask].copy()
        dups_df = df[dup_mask].copy()
        return unique_df, dups_df
