"""Workers picklaveis de nivel de modulo para execucao isolada em processo filho (sem GUI)."""

from __future__ import annotations

from typing import Any

from support_utils.hub.presenters.base import TaskEvent, translate_exception
from support_utils.hub.presenters.pdf_presenter import PdfPresenter
from support_utils.hub.presenters.reconcile_presenter import ReconcilePresenter
from support_utils.pdf_converter import ExtractionStrategy, OutputFormat


def _emit_progress(event_queue: Any, step: int, total: int, message: str) -> None:
    event_queue.put(TaskEvent(kind="progress", step=step, total=total, message=message))


def run_pdf_conversion_worker(
    *,
    input_path: str,
    output_dir: str,
    output_format: OutputFormat,
    strategy: ExtractionStrategy,
    deduplicate_headers: bool,
    event_queue: Any,
    cancel_event: Any,
) -> None:
    """Executa conversao de PDF em processo isolado, evitando disputa de GIL com o Tkinter."""
    try:
        batch = PdfPresenter().convert(
            input_path=input_path,
            output_dir=output_dir,
            output_format=output_format,
            strategy=strategy,
            deduplicate_headers=deduplicate_headers,
            on_progress=lambda s, t, m: _emit_progress(event_queue, s, t, m),
            cancel_event=cancel_event,
        )
        if cancel_event.is_set():
            event_queue.put(TaskEvent(kind="cancelled", message="Operacao cancelada pelo usuario."))
        else:
            event_queue.put(TaskEvent(kind="done", payload=batch))
    except Exception as exc:
        if cancel_event.is_set():
            event_queue.put(TaskEvent(kind="cancelled", message="Operacao cancelada pelo usuario."))
        else:
            event_queue.put(TaskEvent(kind="error", payload=translate_exception(exc)))


def run_reconcile_worker(
    *,
    principal_path: str,
    candidate_path: str,
    reference_path: str,
    output_dir: str,
    report_name: str,
    filter_active: bool,
    use_gds_sr_preset: bool,
    event_queue: Any,
    cancel_event: Any,
) -> None:
    """Executa reconciliacao multi-sinal em processo isolado, devolvendo apenas stats e caminho."""
    try:
        result, saved = ReconcilePresenter().run(
            principal_path=principal_path,
            candidate_path=candidate_path,
            reference_path=reference_path,
            output_dir=output_dir,
            report_name=report_name,
            filter_active=filter_active,
            use_gds_sr_preset=use_gds_sr_preset,
            on_progress=lambda s, t, m: _emit_progress(event_queue, s, t, m),
            cancel_event=cancel_event,
        )
        if cancel_event.is_set():
            event_queue.put(TaskEvent(kind="cancelled", message="Operacao cancelada pelo usuario."))
        else:
            event_queue.put(TaskEvent(kind="done", payload=(result.stats, saved)))
    except Exception as exc:
        if cancel_event.is_set():
            event_queue.put(TaskEvent(kind="cancelled", message="Operacao cancelada pelo usuario."))
        else:
            event_queue.put(TaskEvent(kind="error", payload=translate_exception(exc)))
