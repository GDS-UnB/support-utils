"""Presenter MVP para o modulo conversor-pdfToCsv."""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_PDF_DIR = _REPO_ROOT / "conversor-pdfToCsv"
for _p in (_REPO_ROOT, _PDF_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from conversor import (  # noqa: E402
    BatchConversionResult,
    ConversionOptions,
    ExtractionStrategy,
    OutputFormat,
    PdfConversionEngine,
)


class PdfPresenter:
    """Gerencia validacao preventiva e execucao da conversao de PDFs."""

    def __init__(self, engine: PdfConversionEngine | None = None) -> None:
        self._engine = engine or PdfConversionEngine()

    def validate_inputs(self, input_path: str) -> str | None:
        if not input_path.strip():
            return "Escolha um arquivo PDF ou uma pasta com PDFs."
        p = Path(input_path)
        if not p.exists():
            return f"O caminho selecionado nao existe: {p.name}"
        if p.is_file() and p.suffix.lower() != ".pdf":
            return "O arquivo selecionado precisa ter extensao .pdf."
        return None

    def convert(
        self,
        input_path: str,
        output_dir: str = "",
        output_format: OutputFormat = "ambos",
        strategy: ExtractionStrategy = "default",
        deduplicate_headers: bool = True,
        on_progress: Callable[[int, int, str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> BatchConversionResult:
        err = self.validate_inputs(input_path)
        if err is not None:
            raise ValueError(err)
        opts = ConversionOptions(
            strategy=strategy,
            output_format=output_format,
            deduplicate_headers=deduplicate_headers,
        )
        out = Path(output_dir) if output_dir.strip() else None
        return self._engine.convert_path(
            Path(input_path),
            output_dir=out,
            options=opts,
            on_progress=on_progress,
            cancel_event=cancel_event,
        )
