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

        if not path.exists():
            return FileConversionResult(
                pdf_path=path,
                total_pages=0,
                total_rows=0,
                error=f"Arquivo PDF nao encontrado: {path}",
            )
        if not path.is_file():
            return FileConversionResult(
                pdf_path=path,
                total_pages=0,
                total_rows=0,
                error=f"O caminho informado nao e um arquivo PDF: {path}",
            )

        extractor = self._registry.get(opts.extractor_name)
        pipeline = self._build_cleaner_pipeline(opts)
        warnings: list[str] = []

        try:
            total_pages = extractor.get_page_count(path)
            if on_progress is not None:
                on_progress(0, max(total_pages, 1), f"Abrindo '{path.name}' ({total_pages} pagina(s))...")

            pages_with_tables: set[int] = set()
            headers: list[str] = []
            data_rows: list[list[str]] = []

            for table in extractor.extract_tables(path, opts):
                if cancel_event is not None and cancel_event.is_set():
                    return FileConversionResult(
                        pdf_path=path,
                        total_pages=total_pages,
                        total_rows=len(data_rows),
                        error="Conversao cancelada pelo usuario.",
                    )
                pages_with_tables.add(table.page_number)
                if on_progress is not None:
                    on_progress(
                        table.page_number,
                        max(total_pages, 1),
                        f"Extraindo '{path.name}' — pagina {table.page_number} de {total_pages}...",
                    )
                for raw_row in table.rows:
                    cleaned = pipeline.process_row(raw_row)
                    if cleaned is None:
                        continue
                    if not headers:
                        headers = ["PAGINA", *cleaned] if opts.include_page_column else cleaned
                    else:
                        row_out = [str(table.page_number), *cleaned] if opts.include_page_column else cleaned
                        data_rows.append(row_out)

            pages_without_tables = tuple(p for p in range(1, total_pages + 1) if p not in pages_with_tables)
            if pages_without_tables:
                warnings.append(f"{len(pages_without_tables)} pagina(s) nao continham tabelas estruturadas.")
            if pipeline.column_mismatches > 0:
                warnings.append(
                    f"{pipeline.column_mismatches} linha(s) tiveram contagem de colunas ajustada ao cabecalho."
                )
            if not headers:
                warnings.append("Nenhuma tabela estruturada foi encontrada no PDF.")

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
            msg = str(exc) or type(exc).__name__
            if "password" in msg.lower() or "encrypt" in msg.lower():
                friendly = f"O PDF '{path.name}' parece estar protegido por senha."
            else:
                friendly = f"Falha ao processar '{path.name}': {msg}"
            return FileConversionResult(
                pdf_path=path,
                total_pages=0,
                total_rows=0,
                error=friendly,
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
            if on_progress is not None:
                on_progress(idx, len(pdfs), f"Convertendo PDF {idx} de {len(pdfs)}: {pdf_file.name}")
            results.append(
                self.convert_file(
                    pdf_file,
                    output_dir=output_dir,
                    options=options,
                    cancel_event=cancel_event,
                )
            )
        return BatchConversionResult(files=tuple(results))
