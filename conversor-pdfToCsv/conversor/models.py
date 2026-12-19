"""Modelos imutaveis de dominio para conversao de tabelas PDF."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

OutputFormat = Literal["csv", "xlsx", "ambos"]
ExtractionStrategy = Literal["default", "lattice", "stream"]


@dataclass(frozen=True)
class ExtractedTable:
    """Representa uma tabela bruta extraida de uma pagina especifica do PDF."""

    page_number: int
    rows: tuple[tuple[str | None, ...], ...]


@dataclass(frozen=True)
class ConversionOptions:
    """Parametros de conversao desacoplados da biblioteca extratora."""

    extractor_name: str = "pdfplumber"
    strategy: ExtractionStrategy = "default"
    output_format: OutputFormat = "csv"
    deduplicate_headers: bool = True
    normalize_whitespace: bool = True
    normalize_column_count: bool = True
    include_page_column: bool = False


@dataclass(frozen=True)
class FileConversionResult:
    """Resultado consolidado da conversao de um unico arquivo PDF."""

    pdf_path: Path
    total_pages: int
    total_rows: int
    pages_without_tables: tuple[int, ...] = ()
    headers: tuple[str, ...] = ()
    output_files: tuple[Path, ...] = ()
    warnings: tuple[str, ...] = ()
    error: str | None = None

    @property
    def success(self) -> bool:
        return self.error is None


@dataclass(frozen=True)
class BatchConversionResult:
    """Resultado consolidado de um lote de PDFs."""

    files: tuple[FileConversionResult, ...] = field(default_factory=tuple)

    @property
    def succeeded(self) -> int:
        return sum(1 for item in self.files if item.success)

    @property
    def failed(self) -> int:
        return sum(1 for item in self.files if not item.success)

    @property
    def total_rows(self) -> int:
        return sum(item.total_rows for item in self.files if item.success)
