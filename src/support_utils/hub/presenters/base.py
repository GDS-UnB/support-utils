"""Base dos Presenters: traducao de erros (Nielsen #9) e execucao assincrona cancelavel (#1, #3)."""

from __future__ import annotations

import contextlib
import multiprocessing
import queue
import threading
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

TaskEventKind = Literal["progress", "done", "error", "cancelled"]
ProgressCallback = Callable[[int, int, str], None]


@dataclass(frozen=True)
class FriendlyError:
    """Erro estruturado em 3 partes para exibicao no ErrorCard (zero stack trace cru)."""

    what_happened: str
    how_to_fix: str
    technical_details: str = ""


@dataclass(frozen=True)
class TaskEvent:
    """Evento imutavel enviado por worker thread ou processo filho via Queue."""

    kind: TaskEventKind
    payload: Any = None
    step: int = 0
    total: int = 0
    message: str = ""


DEFAULT_DPI: float = 96.0
ZOOM_PRESETS: tuple[tuple[str, float], ...] = (
    ("90%", 0.9),
    ("100%", 1.0),
    ("110%", 1.1),
    ("125%", 1.25),
)


def parse_ui_scale_env(raw: str | None) -> float | None:
    """Interpreta variável de ambiente SUPPORT_UTILS_SCALE com limite seguro [0.7, 2.0]."""
    if raw is None:
        return None
    cleaned = raw.strip().replace(",", ".")
    if not cleaned:
        return None
    try:
        value = float(cleaned)
    except ValueError:
        return None
    if value <= 0:
        return None
    return max(0.7, min(2.0, value))


def compute_effective_scale(monitor_dpi: float, user_zoom: float = 1.0) -> float:
    """Calcula a escala efetiva combinando DPI do monitor e zoom do usuário em [0.7, 2.5]."""
    dpi_ratio = monitor_dpi / DEFAULT_DPI if monitor_dpi > 0 else 1.0
    zoom_factor = user_zoom if user_zoom > 0 else 1.0
    return round(max(0.7, min(2.5, dpi_ratio * zoom_factor)), 3)


def scaled_pixel_font_size(base_px: int, scale: float, *, minimum_px: int = 9) -> int:
    """Converte tamanho base em px para inteiro negativo (pixels reais no Tcl/Tk)."""
    safe_scale = max(0.5, scale)
    return -max(minimum_px, round(abs(base_px) * safe_scale))


def clamp_window_geometry(
    width: int,
    height: int,
    work_width: int,
    work_height: int,
    *,
    min_width: int = 880,
    min_height: int = 560,
) -> tuple[int, int]:
    """Limita a janela restaurada à área útil do monitor sem cortar rodapé ou bordas."""
    max_w = max(1, work_width - 24)
    max_h = max(1, work_height - 48)
    eff_min_w = min(min_width, max_w)
    eff_min_h = min(min_height, max_h)
    return max(eff_min_w, min(width, max_w)), max(eff_min_h, min(height, max_h))


def parse_zoom_label(label: str) -> float:
    """Converte rótulo de zoom ('90%', '100%', '110%', '125%' ou decimal) em fator numérico."""
    cleaned = label.strip().replace(",", ".")
    if not cleaned:
        return 1.0
    if cleaned.endswith("%"):
        try:
            pct = float(cleaned[:-1].strip())
        except ValueError:
            return 1.0
        if pct <= 0:
            return 1.0
        return max(0.7, min(2.0, pct / 100.0))
    parsed = parse_ui_scale_env(cleaned)
    return 1.0 if parsed is None else parsed


def nearest_zoom_label(zoom: float) -> str:
    """Retorna o rótulo de ZOOM_PRESETS mais próximo do fator informado."""
    safe_zoom = zoom if zoom > 0 else 1.0
    best_label, _ = min(ZOOM_PRESETS, key=lambda item: abs(item[1] - safe_zoom))
    return best_label


def translate_exception(exc: Exception) -> FriendlyError:
    """Converte exceções técnicas em orientações claras em português."""
    details = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    msg = str(exc).strip() or type(exc).__name__

    if isinstance(exc, PermissionError):
        return FriendlyError(
            what_happened="Não foi possível salvar porque o arquivo está aberto em outro programa.",
            how_to_fix="Feche a planilha no Excel (ou outro editor) e clique em 'Tentar novamente'.",
            technical_details=details,
        )
    if isinstance(exc, FileNotFoundError):
        return FriendlyError(
            what_happened=f"O arquivo ou pasta solicitado não foi encontrado: {msg}",
            how_to_fix="Confira se o arquivo não foi movido ou renomeado e selecione-o novamente.",
            technical_details=details,
        )
    if isinstance(exc, KeyError):
        return FriendlyError(
            what_happened=f"Uma coluna esperada não foi encontrada na planilha: {msg}",
            how_to_fix="Verifique os nomes das colunas selecionadas ou escolha outra coluna na lista.",
            technical_details=details,
        )
    if isinstance(exc, ValueError):
        return FriendlyError(
            what_happened=msg,
            how_to_fix="Revise os campos preenchidos nesta etapa e tente novamente.",
            technical_details=details,
        )
    if "password" in msg.lower() or "encrypt" in msg.lower():
        return FriendlyError(
            what_happened="O arquivo está protegido por senha.",
            how_to_fix="Remova a senha do arquivo antes de processá-lo ou escolha outro arquivo.",
            technical_details=details,
        )
    return FriendlyError(
        what_happened=f"Ocorreu um problema inesperado: {msg}",
        how_to_fix="Revise os arquivos selecionados. Se o erro persistir, clique em 'Copiar diagnóstico técnico' e envie para a equipe técnica.",
        technical_details=details,
    )


class TaskRunner:
    """Executa tarefas pesadas em thread ou processo filho isolado com fila segura."""

    def __init__(self) -> None:
        self._cancel_event: Any = threading.Event()
        self._thread: threading.Thread | None = None
        self._process: multiprocessing.process.BaseProcess | None = None
        self._event_queue: Any = None
        self._local_events: queue.Queue[TaskEvent] = queue.Queue()
        self._terminal_emitted = False

    @property
    def cancel_event(self) -> Any:
        return self._cancel_event

    @property
    def is_running(self) -> bool:
        thread_alive = self._thread is not None and self._thread.is_alive()
        proc_alive = self._process is not None and self._process.is_alive()
        return thread_alive or proc_alive

    def _reset_local_state(self) -> None:
        self._terminal_emitted = False
        while True:
            try:
                self._local_events.get_nowait()
            except queue.Empty:
                break

    def cancel(self) -> None:
        self._cancel_event.set()
        if self._process is not None and self._process.is_alive():
            self._process.terminate()
            self._process.join(timeout=1.0)
            if not self._terminal_emitted:
                self._terminal_emitted = True
            self._local_events.put(TaskEvent(kind="cancelled", message="Operação cancelada pelo usuário."))

    def run_async(
        self,
        fn: Callable[[threading.Event], Any],
        on_success: Callable[[Any], None],
        on_error: Callable[[FriendlyError], None],
    ) -> None:
        """Execucao assincrona simples em worker thread (retrocompativel)."""
        cancel_ev = threading.Event()
        self._cancel_event = cancel_ev

        def _worker() -> None:
            try:
                result = fn(cancel_ev)
                on_success(result)
            except Exception as exc:
                on_error(translate_exception(exc))

        self._thread = threading.Thread(target=_worker, daemon=True)
        self._thread.start()

    def run_queued_thread(
        self,
        fn: Callable[[ProgressCallback, threading.Event], Any],
    ) -> None:
        """Executa tarefa I/O em thread daemon enviando eventos apenas pela Queue."""
        self.cleanup()
        self._reset_local_state()
        event_q: queue.Queue[TaskEvent] = queue.Queue()
        cancel_ev = threading.Event()
        self._event_queue = event_q
        self._cancel_event = cancel_ev

        def _progress(step: int, total: int, message: str) -> None:
            event_q.put(TaskEvent(kind="progress", step=step, total=total, message=message))

        def _worker() -> None:
            try:
                result = fn(_progress, cancel_ev)
                if cancel_ev.is_set():
                    event_q.put(TaskEvent(kind="cancelled", message="Operação cancelada pelo usuário."))
                else:
                    event_q.put(TaskEvent(kind="done", payload=result))
            except Exception as exc:
                if cancel_ev.is_set():
                    event_q.put(TaskEvent(kind="cancelled", message="Operação cancelada pelo usuário."))
                else:
                    event_q.put(TaskEvent(kind="error", payload=translate_exception(exc)))

        self._thread = threading.Thread(target=_worker, daemon=True)
        self._thread.start()

    def run_in_process(
        self,
        worker_fn: Callable[..., None],
        kwargs: dict[str, Any],
    ) -> None:
        """Executa tarefa CPU/GIL pesada em processo filho isolado (spawn no Windows)."""
        self.cleanup()
        self._reset_local_state()
        ctx = multiprocessing.get_context("spawn")
        event_q = ctx.Queue()
        cancel_ev = ctx.Event()
        self._event_queue = event_q
        self._cancel_event = cancel_ev

        proc_kwargs = {**kwargs, "event_queue": event_q, "cancel_event": cancel_ev}
        self._process = ctx.Process(target=worker_fn, kwargs=proc_kwargs, daemon=True)
        self._process.start()

    def _drain_queue(self, q: Any, out: list[TaskEvent]) -> None:
        if q is None:
            return
        while True:
            try:
                event: TaskEvent = q.get_nowait()
            except (queue.Empty, OSError, ValueError):
                break
            if event.kind in ("done", "error", "cancelled"):
                self._terminal_emitted = True
            out.append(event)

    def poll_events(self) -> list[TaskEvent]:
        """Drena todos os eventos pendentes de forma nao-bloqueante na thread principal."""
        events: list[TaskEvent] = []
        self._drain_queue(self._event_queue, events)
        self._drain_queue(self._local_events, events)

        if self._process is not None and not self._process.is_alive() and not self._terminal_emitted:
            exit_code = self._process.exitcode
            self._terminal_emitted = True
            if self._cancel_event.is_set():
                events.append(TaskEvent(kind="cancelled", message="Operação cancelada pelo usuário."))
            elif exit_code not in (0, None):
                events.append(
                    TaskEvent(
                        kind="error",
                        payload=FriendlyError(
                            what_happened=f"O processo em segundo plano foi encerrado inesperadamente (código {exit_code}).",
                            how_to_fix="Tente novamente com arquivos menores ou clique em 'Copiar diagnóstico técnico'.",
                        ),
                    )
                )
        return events

    def cleanup(self) -> None:
        """Fecha fila IPC e aguarda encerramento breve do processo filho."""
        if self._process is not None:
            if self._process.is_alive():
                self._process.terminate()
            self._process.join(timeout=0.3)
            self._process = None
        if self._event_queue is not None and hasattr(self._event_queue, "close"):
            with contextlib.suppress(OSError, ValueError):
                self._event_queue.close()
                if hasattr(self._event_queue, "join_thread"):
                    self._event_queue.join_thread()
        self._event_queue = None
        self._thread = None
