"""Motor de conversao PDF -> CSV/XLSX desacoplado de biblioteca (DIP)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path

from .cleaners import TableCleanerPipeline, WhitespaceAndNewlineCleaner
from .exporters import export_conversion_result
from .extractors import ExtractorRegistry, create_default_extractor_registry
from .models import (
    BatchConversionResult,
    ConversionOptions,
    FileConversionResult,
)

ProgressCallback = Callable[[int, int, str], None]


def resolve_default_output_dir(pdf_path: Path) -> Path:
    """Calcula pasta de saida segura usando Path (corrige o antigo bug de split('.'))."""
    return pdf_path.parent / f"output_{pdf_path.stem}"


class PdfConversionEngine:
    """Orquestra extracao, limpeza e exportacao de um PDF ou de uma pasta em lote."""

    def __init__(self, registry: ExtractorRegistry | None = None) -> None:
        self._registry = registry or create_default_extractor_registry()

    def _build_cleaner_pipeline(self, options: ConversionOptions) -> TableCleanerPipeline:
        cleaners = (WhitespaceAndNewlineCleaner(),) if options.normalize_whitespace else ()
        return TableCleanerPipeline(
            row_cleaners=cleaners,
            deduplicate_headers=options.deduplicate_headers,
            normalize_column_count=options.normalize_column_count,
        )

    @staticmethod
    def _validate_pdf_path(path: Path) -> FileConversionResult | None:
        if not path.exists():
            return FileConversionResult(
                pdf_path=path, total_pages=0, total_rows=0, error=f"Arquivo PDF nao encontrado: {path}"
            )
        if not path.is_file():
            return FileConversionResult(
                pdf_path=path,
                total_pages=0,
                total_rows=0,
                error=f"O caminho informado nao e um arquivo PDF: {path}",
            )
        return None

    @staticmethod
    def _append_cleaned_rows(
        raw_rows: object,
        page_number: int,
        opts: ConversionOptions,
        pipeline: TableCleanerPipeline,
        headers: list[str],
        data_rows: list[list[str]],
    ) -> list[str]:
        for raw_row in raw_rows:  # type: ignore[attr-defined]
            cleaned = pipeline.process_row(raw_row)
            if cleaned is None:
                continue
            if not headers:
                headers = ["PAGINA", *cleaned] if opts.include_page_column else cleaned
            else:
                data_rows.append([str(page_number), *cleaned] if opts.include_page_column else cleaned)
        return headers

    @classmethod
    def _extract_fallback(
        cls,
        extractor: object,
        path: Path,
        opts: ConversionOptions,
        pipeline: TableCleanerPipeline,
        total_pages: int,
        on_progress: ProgressCallback | None,
        cancel_event: threading.Event | None,
    ) -> tuple[list[str], list[list[str]], set[int], bool]:
        pages_with_tables: set[int] = set()
        headers: list[str] = []
        data_rows: list[list[str]] = []

        for table in extractor.extract_tables(path, opts):  # type: ignore[attr-defined]
            if cancel_event is not None and cancel_event.is_set():
                return headers, data_rows, pages_with_tables, True
            pages_with_tables.add(table.page_number)
            if on_progress is not None:
                on_progress(
                    table.page_number,
                    max(total_pages, 1),
                    f"Extraindo '{path.name}' — pagina {table.page_number} de {total_pages}...",
                )
            headers = cls._append_cleaned_rows(
                table.rows, table.page_number, opts, pipeline, headers, data_rows
            )

        return headers, data_rows, pages_with_tables, False

    @classmethod
    def _extract_single_pass(
        cls,
        extractor: object,
        path: Path,
        opts: ConversionOptions,
        pipeline: TableCleanerPipeline,
        on_progress: ProgressCallback | None,
        cancel_event: threading.Event | None,
    ) -> tuple[list[str], list[list[str]], set[int], int, bool]:
        pages_with_tables: set[int] = set()
        headers: list[str] = []
        data_rows: list[list[str]] = []
        total_pages = 0

        def _on_page(page_idx: int, total: int) -> None:
            if on_progress is not None:
                on_progress(
                    page_idx,
                    max(total, 1),
                    f"Extraindo '{path.name}' — pagina {page_idx} de {total}...",
                )

        if on_progress is not None:
            on_progress(0, 1, f"Abrindo '{path.name}'...")

        stream = extractor.iter_tables_single_pass(  # type: ignore[attr-defined]
            path, opts, on_page=_on_page, cancel_event=cancel_event
        )
        for pages_count, table in stream:
            total_pages = pages_count
            if cancel_event is not None and cancel_event.is_set():
                return headers, data_rows, pages_with_tables, total_pages, True
            if table is None:
                continue
            pages_with_tables.add(table.page_number)
            headers = cls._append_cleaned_rows(
                table.rows, table.page_number, opts, pipeline, headers, data_rows
            )

        cancelled = cancel_event is not None and cancel_event.is_set()
        return headers, data_rows, pages_with_tables, total_pages, cancelled

    @staticmethod
    def _make_batch_progress_cb(
        on_progress: ProgressCallback,
        file_idx: int,
        total_files: int,
        filename: str,
    ) -> ProgressCallback:
        overall_total = max(total_files, 1) * 100

        def _sub_progress(page_step: int, page_total: int, page_msg: str) -> None:
            ratio = max(0.0, min(1.0, page_step / max(page_total, 1)))
            overall_step = (file_idx - 1) * 100 + int(100 * ratio)
            on_progress(
                overall_step, overall_total, f"PDF {file_idx}/{total_files} ({filename}) — {page_msg}"
            )

        return _sub_progress

    @staticmethod
    def _build_warnings(
        pages_without_tables: tuple[int, ...],
        column_mismatches: int,
        headers: list[str],
    ) -> list[str]:
        warnings: list[str] = []
        if pages_without_tables:
            warnings.append(f"{len(pages_without_tables)} pagina(s) nao continham tabelas estruturadas.")
        if column_mismatches > 0:
            warnings.append(
                f"{column_mismatches} linha(s) tiveram contagem de colunas ajustada ao cabecalho."
            )
        if not headers:
            warnings.append("Nenhuma tabela estruturada foi encontrada no PDF.")
        return warnings

    @staticmethod
    def _format_conversion_error(path: Path, exc: Exception) -> str:
        msg = str(exc) or type(exc).__name__
        if "password" in msg.lower() or "encrypt" in msg.lower():
            return f"O PDF '{path.name}' parece estar protegido por senha."
        return f"Falha ao processar '{path.name}': {msg}"

    def convert_file(
        self,
        pdf_path: Path,
        output_dir: Path | None = None,
        options: ConversionOptions | None = None,
        on_progress: ProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
    ) -> FileConversionResult:
        opts = options or ConversionOptions()
        path = Path(pdf_path)

        invalid = self._validate_pdf_path(path)
        if invalid is not None:
            return invalid

        extractor = self._registry.get(opts.extractor_name)
        pipeline = self._build_cleaner_pipeline(opts)

        try:
            if hasattr(extractor, "iter_tables_single_pass"):
                headers, data_rows, pages_with_tables, total_pages, cancelled = self._extract_single_pass(
                    extractor, path, opts, pipeline, on_progress, cancel_event
                )
            else:
                total_pages = extractor.get_page_count(path)
                if on_progress is not None:
                    on_progress(0, max(total_pages, 1), f"Abrindo '{path.name}' ({total_pages} pagina(s))...")
                headers, data_rows, pages_with_tables, cancelled = self._extract_fallback(
                    extractor, path, opts, pipeline, total_pages, on_progress, cancel_event
                )

            if cancelled:
                return FileConversionResult(
                    pdf_path=path,
                    total_pages=total_pages,
                    total_rows=len(data_rows),
                    error="Conversao cancelada pelo usuario.",
                )

            if on_progress is not None:
                on_progress(
                    max(total_pages, 1),
                    max(total_pages, 1),
                    f"Salvando planilhas de '{path.name}'...",
                )

            pages_without_tables = tuple(p for p in range(1, total_pages + 1) if p not in pages_with_tables)
            warnings = self._build_warnings(pages_without_tables, pipeline.column_mismatches, headers)
            target_dir = output_dir if output_dir is not None else resolve_default_output_dir(path)
            written = export_conversion_result(
                headers=headers,
                data_rows=data_rows,
                output_dir=target_dir,
                base_name=path.stem,
                output_format=opts.output_format,
                total_pages=total_pages,
                pages_without_tables=pages_without_tables,
                warnings=tuple(warnings),
            )
            return FileConversionResult(
                pdf_path=path,
                total_pages=total_pages,
                total_rows=len(data_rows),
                pages_without_tables=pages_without_tables,
                headers=tuple(headers),
                output_files=written,
                warnings=tuple(warnings),
            )
        except Exception as exc:
            return FileConversionResult(
                pdf_path=path,
                total_pages=0,
                total_rows=0,
                error=self._format_conversion_error(path, exc),
            )

    def convert_path(
        self,
        input_path: Path,
        output_dir: Path | None = None,
        options: ConversionOptions | None = None,
        on_progress: ProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
    ) -> BatchConversionResult:
        """Converte um unico arquivo PDF ou todos os PDFs de uma pasta (modo lote)."""
        path = Path(input_path)
        if not path.exists():
            return BatchConversionResult(
                files=(
                    FileConversionResult(
                        pdf_path=path,
                        total_pages=0,
                        total_rows=0,
                        error=f"Caminho nao encontrado: {path}",
                    ),
                )
            )
        if path.is_file():
            return BatchConversionResult(
                files=(
                    self.convert_file(
                        path,
                        output_dir=output_dir,
                        options=options,
                        on_progress=on_progress,
                        cancel_event=cancel_event,
                    ),
                )
            )

        pdfs = sorted(p for p in path.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")
        if not pdfs:
            return BatchConversionResult(
                files=(
                    FileConversionResult(
                        pdf_path=path,
                        total_pages=0,
                        total_rows=0,
                        error=f"Nenhum arquivo .pdf encontrado na pasta: {path}",
                    ),
                )
            )

        results: list[FileConversionResult] = []
        for idx, pdf_file in enumerate(pdfs, start=1):
            if cancel_event is not None and cancel_event.is_set():
                break
            sub_progress = (
                self._make_batch_progress_cb(on_progress, idx, len(pdfs), pdf_file.name)
                if on_progress is not None
                else None
            )
            results.append(
                self.convert_file(
                    pdf_file,
                    output_dir=output_dir,
                    options=options,
                    on_progress=sub_progress,
                    cancel_event=cancel_event,
                )
            )
        return BatchConversionResult(files=tuple(results))
