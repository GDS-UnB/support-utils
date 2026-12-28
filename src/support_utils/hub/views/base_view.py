"""Classe base para as views de modulos no Hub Grafico (elimina duplicacao de layout e erros)."""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable, Sequence
from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from support_utils.core.os_utils import open_path_cross_platform
from support_utils.hub.components import ErrorCard, HelpDialog, ProgressPanel
from support_utils.hub.presenters import FriendlyError, TaskEvent, TaskRunner
from support_utils.hub.theme import FONTS, PALETTE, SPACING


class BaseModuleView(ctk.CTkScrollableFrame):
    """Fornece cabecalho, cards, seletores de arquivo/pasta, barra de acao e tratamento de erro."""

    POLL_INTERVAL_MS = 50

    def __init__(self, master: Any) -> None:
        super().__init__(master, fg_color=PALETTE["bg"])
        self._runner = TaskRunner()
        self._error_widget: ErrorCard | None = None
        self._last_output = ""
        self._error_slot: ctk.CTkFrame | None = None
        self._run_btn: ctk.CTkButton | None = None
        self._open_btn: ctk.CTkButton | None = None
        self._progress: ProgressPanel | None = None
        self._status_lbl: ctk.CTkLabel | None = None
        self._poll_job: str | None = None
        self._on_task_done: Callable[[Any], None] | None = None
        self._on_task_error: Callable[[FriendlyError], None] | None = None
        self._on_task_cancelled: Callable[[str], None] | None = None

    def build_header(self, title: str, subtitle: str, help_title: str, help_text: str) -> None:
        """Renderiza titulo, botao de ajuda e subtitulo no topo da view."""
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=SPACING["page_pad"], pady=(SPACING["page_pad"], 4))
        ctk.CTkLabel(header, text=title, font=FONTS["title"], text_color=PALETTE["text"]).pack(side="left")
        ctk.CTkButton(
            header,
            text="? Ajuda",
            width=84,
            command=lambda: HelpDialog(self, help_title, help_text),
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
        ).pack(side="right")

        ctk.CTkLabel(
            self,
            text=subtitle,
            font=FONTS["subtitle"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=SPACING["page_pad"], pady=(0, 14))

    def create_card(self) -> ctk.CTkFrame:
        """Cria um cartao padronizado com borda sutil."""
        card = ctk.CTkFrame(
            self,
            fg_color=PALETTE["surface"],
            border_color=PALETTE["border"],
            border_width=1,
            corner_radius=12,
        )
        card.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 12))
        return card

    def add_file_picker_row(
        self,
        parent: Any,
        label: str,
        var: ctk.StringVar,
        *,
        filetypes: Sequence[tuple[str, str]] = (("Planilhas CSV/Excel", "*.csv *.xlsx *.xlsm"),),
        button_text: str = "Escolher",
        placeholder: str = "",
        on_picked: Callable[[str], None] | None = None,
    ) -> ctk.CTkFrame:
        """Adiciona rotulo + campo de texto + botao para escolher arquivo."""
        ctk.CTkLabel(parent, text=label, font=FONTS["body_bold"], text_color=PALETTE["text"]).pack(
            anchor="w", padx=16, pady=(10, 4)
        )
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=16)
        ctk.CTkEntry(row, textvariable=var, placeholder_text=placeholder).pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )

        def _pick() -> None:
            chosen = filedialog.askopenfilename(title=label, filetypes=list(filetypes))
            if chosen:
                var.set(chosen)
                if on_picked is not None:
                    on_picked(chosen)

        ctk.CTkButton(
            row,
            text=button_text,
            width=105,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=_pick,
        ).pack(side="left")
        return row

    def add_dir_picker_row(
        self,
        parent: Any,
        label: str,
        var: ctk.StringVar,
        *,
        button_text: str = "Escolher pasta",
        placeholder: str = "",
    ) -> ctk.CTkFrame:
        """Adiciona rotulo + campo de texto + botao para escolher pasta."""
        ctk.CTkLabel(parent, text=label, font=FONTS["body_bold"], text_color=PALETTE["text"]).pack(
            anchor="w", padx=16, pady=(10, 4)
        )
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=16)
        ctk.CTkEntry(row, textvariable=var, placeholder_text=placeholder).pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )

        def _pick() -> None:
            chosen = filedialog.askdirectory(title=label)
            if chosen:
                var.set(chosen)

        ctk.CTkButton(
            row,
            text=button_text,
            width=115,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=_pick,
        ).pack(side="left")
        return row

    def build_error_slot(self) -> ctk.CTkFrame:
        """Cria o espaco reservado para o ErrorCard amigavel."""
        slot = ctk.CTkFrame(self, fg_color="transparent")
        slot.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 8))
        self._error_slot = slot
        return slot

    def build_progress_panel(self) -> ProgressPanel:
        """Cria o painel padronizado de progresso com cancelamento."""
        panel = ProgressPanel(self, on_cancel=self._runner.cancel)
        panel.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 20))
        self._progress = panel
        return panel

    def build_action_bar(
        self,
        *,
        run_text: str,
        on_run: Callable[[], None],
        open_text: str = "Abrir pasta de saida",
        run_width: int = 185,
        open_width: int = 165,
        run_initially_disabled: bool = True,
        with_status_label: bool = False,
        with_progress: bool = True,
    ) -> ctk.CTkFrame:
        """Cria barra padronizada de acoes, slot de erro e painel de progresso."""
        action_row = ctk.CTkFrame(self, fg_color="transparent")
        action_row.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 10 if with_progress else 20))

        self._run_btn = ctk.CTkButton(
            action_row,
            text=run_text,
            command=on_run,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            state="disabled" if run_initially_disabled else "normal",
            width=run_width,
        )
        self._run_btn.pack(side="right")

        self._open_btn = ctk.CTkButton(
            action_row,
            text=open_text,
            command=self.open_last_output,
            fg_color=PALETTE["success_fg"],
            hover_color="#14532D",
            state="disabled",
            width=open_width,
        )
        self._open_btn.pack(side="right", padx=(0, 10))

        if with_status_label:
            self._status_lbl = ctk.CTkLabel(
                action_row, text="", font=FONTS["small"], text_color=PALETTE["success_fg"]
            )
            self._status_lbl.pack(side="left")

        if self._error_slot is None:
            self.build_error_slot()
        if with_progress:
            self.build_progress_panel()
        return action_row

    def clear_error(self) -> None:
        if self._error_widget is not None:
            self._error_widget.destroy()
            self._error_widget = None

    def show_error(self, err: FriendlyError, on_retry: Callable[[], None] | None = None) -> None:
        self.clear_error()
        if self._error_slot is None:
            return
        self._error_widget = ErrorCard(
            self._error_slot,
            err,
            on_retry=on_retry,
            on_dismiss=self.clear_error,
        )
        self._error_widget.pack(fill="x")

    def open_last_output(self) -> None:
        if self._last_output:
            open_path_cross_platform(Path(self._last_output))

    def _cancel_poll(self) -> None:
        if self._poll_job is not None:
            with contextlib.suppress(tk.TclError):
                self.after_cancel(self._poll_job)
            self._poll_job = None

    def run_background_task(
        self,
        *,
        start_message: str,
        on_done: Callable[[Any], None],
        on_error: Callable[[FriendlyError], None],
        on_cancelled: Callable[[str], None] | None = None,
        thread_fn: Callable[[Callable[[int, int, str], None], Any], Any] | None = None,
        process_worker: Callable[..., None] | None = None,
        process_kwargs: dict[str, Any] | None = None,
    ) -> None:
        """Executa tarefa em thread ou processo filho e drena eventos na thread principal."""
        self._cancel_poll()
        self._on_task_done = on_done
        self._on_task_error = on_error
        self._on_task_cancelled = on_cancelled

        if self._progress is not None:
            self._progress.start(start_message)

        if process_worker is not None:
            self._runner.run_in_process(process_worker, process_kwargs or {})
        elif thread_fn is not None:
            self._runner.run_queued_thread(thread_fn)
        else:
            raise ValueError("Informe process_worker ou thread_fn para run_background_task.")

        self._poll_job = self.after(self.POLL_INTERVAL_MS, self._poll_runner)

    def _handle_terminal_event(self, event: TaskEvent) -> None:
        self._cancel_poll()
        self._runner.cleanup()
        if event.kind == "done" and self._on_task_done is not None:
            self._on_task_done(event.payload)
        elif event.kind == "error" and self._on_task_error is not None:
            self._on_task_error(event.payload)
        elif event.kind == "cancelled":
            msg = event.message or "Operacao cancelada pelo usuario."
            if self._on_task_cancelled is not None:
                self._on_task_cancelled(msg)
            elif self._progress is not None:
                self._progress.finish(msg, ok=False, cancelled=True)

    def _poll_runner(self) -> None:
        self._poll_job = None
        if not self.winfo_exists():
            self._runner.cleanup()
            return

        events = self._runner.poll_events()
        progress_events = [ev for ev in events if ev.kind == "progress"]
        if progress_events and self._progress is not None:
            for ev in progress_events[:-1]:
                self._progress.append_log_only(ev.message)
            last = progress_events[-1]
            self._progress.update_progress(last.step, last.total, last.message)

        terminal = next((ev for ev in events if ev.kind in ("done", "error", "cancelled")), None)
        if terminal is not None:
            self._handle_terminal_event(terminal)
            return

        self._poll_job = self.after(self.POLL_INTERVAL_MS, self._poll_runner)
