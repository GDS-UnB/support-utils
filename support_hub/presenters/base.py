"""Base dos Presenters: traducao de erros (Nielsen #9) e execucao assincrona cancelavel (#1, #3)."""

from __future__ import annotations

import threading
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class FriendlyError:
    """Erro estruturado em 3 partes para exibicao no ErrorCard (zero stack trace cru)."""

    what_happened: str
    how_to_fix: str
    technical_details: str = ""


def translate_exception(exc: Exception) -> FriendlyError:
    """Converte excecoes tecnicas em orientacoes claras em portugues."""
    details = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    msg = str(exc).strip() or type(exc).__name__

    if isinstance(exc, PermissionError):
        return FriendlyError(
            what_happened="Nao foi possivel salvar porque o arquivo esta aberto em outro programa.",
            how_to_fix="Feche a planilha no Excel (ou outro editor) e clique em 'Tentar novamente'.",
            technical_details=details,
        )
    if isinstance(exc, FileNotFoundError):
        return FriendlyError(
            what_happened=f"O arquivo ou pasta solicitado nao foi encontrado: {msg}",
            how_to_fix="Confira se o arquivo nao foi movido ou renomeado e selecione-o novamente.",
            technical_details=details,
        )
    if isinstance(exc, KeyError):
        return FriendlyError(
            what_happened=f"Uma coluna esperada nao foi encontrada na planilha: {msg}",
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
            what_happened="O arquivo esta protegido por senha.",
            how_to_fix="Remova a senha do arquivo antes de processa-lo ou escolha outro arquivo.",
            technical_details=details,
        )
    return FriendlyError(
        what_happened=f"Ocorreu um problema inesperado: {msg}",
        how_to_fix="Revise os arquivos selecionados. Se o erro persistir, clique em 'Copiar diagnostico tecnico' e envie para a equipe tecnica.",
        technical_details=details,
    )


class TaskRunner:
    """Executa tarefas pesadas em worker thread com suporte a cancelamento."""

    def __init__(self) -> None:
        self._cancel_event = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def cancel_event(self) -> threading.Event:
        return self._cancel_event

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run_async(
        self,
        fn: Callable[[threading.Event], Any],
        on_success: Callable[[Any], None],
        on_error: Callable[[FriendlyError], None],
    ) -> None:
        self._cancel_event.clear()

        def _worker() -> None:
            try:
                result = fn(self._cancel_event)
                on_success(result)
            except Exception as exc:
                on_error(translate_exception(exc))

        self._thread = threading.Thread(target=_worker, daemon=True)
        self._thread.start()
