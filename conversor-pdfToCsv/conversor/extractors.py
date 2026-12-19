"""Extratores de tabelas PDF plugaveis (Strategy + Registry OCP)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any, Protocol

from .models import ConversionOptions, ExtractedTable


class PdfTableExtractor(Protocol):
    """Contrato minimo para qualquer biblioteca de extracao de tabelas PDF."""

    name: str

    def get_page_count(self, pdf_path: Path) -> int: ...

    def extract_tables(self, pdf_path: Path, options: ConversionOptions) -> Iterator[ExtractedTable]: ...


def _build_pdfplumber_settings(strategy: str) -> dict[str, Any] | None:
    if strategy == "lattice":
        return {
            "vertical_strategy": "lines",
            "horizontal_strategy": "lines",
        }
    if strategy == "stream":
        return {
            "vertical_strategy": "text",
            "horizontal_strategy": "text",
        }
    return None


class PdfPlumberExtractor:
    """Adaptador padrao baseado em pdfplumber."""

    name = "pdfplumber"

    def get_page_count(self, pdf_path: Path) -> int:
        import pdfplumber

        with pdfplumber.open(pdf_path) as pdf:
            return len(pdf.pages)

    def extract_tables(self, pdf_path: Path, options: ConversionOptions) -> Iterator[ExtractedTable]:
        import pdfplumber

        settings = _build_pdfplumber_settings(options.strategy)
        with pdfplumber.open(pdf_path) as pdf:
            for page_idx, page in enumerate(pdf.pages, start=1):
                tables = page.extract_tables(table_settings=settings) if settings else page.extract_tables()
                if not tables:
                    continue
                for table in tables:
                    if not table:
                        continue
                    frozen_rows = tuple(tuple(cell for cell in row) for row in table)
                    yield ExtractedTable(page_number=page_idx, rows=frozen_rows)


class ExtractorRegistry:
    """Registro extensivel de extratores PDF (permite plugar PyMuPDF, Camelot, Docling etc.)."""

    def __init__(self) -> None:
        self._extractors: dict[str, PdfTableExtractor] = {}

    def register(self, extractor: PdfTableExtractor) -> ExtractorRegistry:
        self._extractors[extractor.name.strip().lower()] = extractor
        return self

    def available(self) -> tuple[str, ...]:
        return tuple(sorted(self._extractors.keys()))

    def get(self, name: str) -> PdfTableExtractor:
        key = name.strip().lower()
        extractor = self._extractors.get(key)
        if extractor is None:
            available = ", ".join(self.available())
            raise ValueError(f"Extrator PDF '{name}' nao registrado. Opcoes disponiveis: {available}.")
        return extractor


def create_default_extractor_registry() -> ExtractorRegistry:
    """Cria o registro padrao com o adaptador pdfplumber."""
    return ExtractorRegistry().register(PdfPlumberExtractor())
