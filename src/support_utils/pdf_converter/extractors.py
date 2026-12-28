"""Extratores de tabelas PDF plugaveis (Strategy + Registry OCP)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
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
        for _, table in self.iter_tables_single_pass(pdf_path, options):
            if table is not None:
                yield table

    @staticmethod
    def _iter_page_extracted_tables(
        page_idx: int,
        page: Any,
        settings: dict[str, Any] | None,
    ) -> list[ExtractedTable]:
        tables = page.extract_tables(table_settings=settings) if settings else page.extract_tables()
        return [
            ExtractedTable(
                page_number=page_idx,
                rows=tuple(tuple(cell for cell in row) for row in table),
            )
            for table in (tables or ())
            if table
        ]

    def iter_tables_single_pass(
        self,
        pdf_path: Path,
        options: ConversionOptions,
        on_page: Callable[[int, int], None] | None = None,
        cancel_event: Any = None,
    ) -> Iterator[tuple[int, ExtractedTable | None]]:
        """Abre o PDF uma unica vez, reportando progresso antes de cada pagina."""
        import pdfplumber

        settings = _build_pdfplumber_settings(options.strategy)
        with pdfplumber.open(pdf_path) as pdf:
            total_pages = len(pdf.pages)
            if total_pages == 0:
                yield (0, None)
                return
            for page_idx, page in enumerate(pdf.pages, start=1):
                if cancel_event is not None and cancel_event.is_set():
                    return
                if on_page is not None:
                    on_page(page_idx, total_pages)
                extracted = self._iter_page_extracted_tables(page_idx, page, settings)
                if not extracted:
                    yield (total_pages, None)
                    continue
                for table in extracted:
                    yield (total_pages, table)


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
