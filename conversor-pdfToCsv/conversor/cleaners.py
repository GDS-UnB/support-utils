"""Cadeia de limpeza e normalizacao de linhas extraidas de PDFs (Chain of Responsibility)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Protocol


class RowCleaner(Protocol):
    """Contrato para sanitizacao de uma linha extraida de tabela PDF."""

    def clean(self, row: list[str | None]) -> list[str]: ...


class WhitespaceAndNewlineCleaner:
    """Converte None em '' e colapsa quebras de linha internas (ex.: PDFs do SIGAA)."""

    _MULTI_SPACE = re.compile(r"\s+")

    def clean(self, row: list[str | None]) -> list[str]:
        cleaned: list[str] = []
        for cell in row:
            if cell is None:
                cleaned.append("")
                continue
            text = str(cell).replace("\r", " ").replace("\n", " ")
            text = self._MULTI_SPACE.sub(" ", text).strip()
            cleaned.append(text)
        return cleaned


class RepeatedHeaderDeduplicator:
    """Detecta e ignora cabecalhos repetidos entre paginas do mesmo PDF."""

    def __init__(self) -> None:
        self._header_key: tuple[str, ...] | None = None

    @staticmethod
    def _normalize_row(row: Sequence[str]) -> tuple[str, ...]:
        return tuple(re.sub(r"\s+", " ", cell.strip()).upper() for cell in row)

    def reset(self) -> None:
        self._header_key = None

    def is_duplicate_header(self, row: Sequence[str]) -> bool:
        key = self._normalize_row(row)
        if self._header_key is None:
            self._header_key = key
            return False
        return key == self._header_key


class ColumnCountNormalizer:
    """Garante que todas as linhas possuam a mesma quantidade de colunas do cabecalho."""

    def __init__(self) -> None:
        self._expected_len: int | None = None
        self.mismatch_count: int = 0

    def reset(self) -> None:
        self._expected_len = None
        self.mismatch_count = 0

    def normalize(self, row: list[str]) -> tuple[list[str], bool]:
        if self._expected_len is None:
            self._expected_len = len(row)
            return row, False
        if len(row) == self._expected_len:
            return row, False
        self.mismatch_count += 1
        if len(row) < self._expected_len:
            return row + [""] * (self._expected_len - len(row)), True
        return row[: self._expected_len], True


class TableCleanerPipeline:
    """Orquestra cleaners por linha, deduplicacao de cabecalho e alinhamento de colunas."""

    def __init__(
        self,
        row_cleaners: Sequence[RowCleaner] | None = None,
        deduplicate_headers: bool = True,
        normalize_column_count: bool = True,
    ) -> None:
        self._row_cleaners: tuple[RowCleaner, ...] = (
            tuple(row_cleaners) if row_cleaners is not None else (WhitespaceAndNewlineCleaner(),)
        )
        self._dedup = RepeatedHeaderDeduplicator() if deduplicate_headers else None
        self._col_norm = ColumnCountNormalizer() if normalize_column_count else None

    def reset(self) -> None:
        if self._dedup is not None:
            self._dedup.reset()
        if self._col_norm is not None:
            self._col_norm.reset()

    @property
    def column_mismatches(self) -> int:
        return self._col_norm.mismatch_count if self._col_norm is not None else 0

    def process_row(self, raw_row: Sequence[str | None]) -> list[str] | None:
        current: list[str] = [("" if cell is None else str(cell)) for cell in raw_row]
        for cleaner in self._row_cleaners:
            current = cleaner.clean(list(current))
        if not any(cell.strip() for cell in current):
            return None
        if self._dedup is not None and self._dedup.is_duplicate_header(current):
            return None
        if self._col_norm is not None:
            current, _ = self._col_norm.normalize(current)
        return current
