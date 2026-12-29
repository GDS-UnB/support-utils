"""Classe base para as views de módulos no Hub Gráfico (chrome fixo fora do scroll e UX consistente)."""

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


class BaseModuleView(ctk.CTkFrame):
    """Fornece cabeçalho fixo, corpo rolável, rodapé fixo, seletores e execução em segundo plano."""

    POLL_INTERVAL_MS = 50

    def __init__(
        self,
        master: Any,
        *,
        on_running_change: Callable[[bool], None] | None = None,
    ) -> None:
        super().__init__(master, fg_color=PALETTE["bg"], corner_radius=0)
        self._runner = TaskRunner()
        self._on_running_change = on_running_change
        self._error_widget: ErrorCard | None = None
        self._last_output = ""
        self._error_slot: ctk.CTkFrame | None = None
        self._footer_sep: ctk.CTkFrame | None = None
        self._run_btn: ctk.CTkButton | None = None
        self._open_btn: ctk.CTkButton | None = None
        self._hint_lbl: ctk.CTkLabel | None = None
        self._progress: ProgressPanel | None = None
        self._status_lbl: ctk.CTkLabel | None = None
        self._poll_job: str | None = None
        self._on_task_done: Callable[[Any], None] | None = None
        self._on_task_error: Callable[[FriendlyError], None] | None = None
        self._on_task_cancelled: Callable[[str], None] | None = None

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._header_frame = ctk.CTkFrame(self, fg_color=PALETTE["bg"], corner_radius=0)
        self._header_frame.grid(row=0, column=0, sticky="ew")

        self._scroll_body = ctk.CTkScrollableFrame(self, fg_color=PALETTE["bg"], corner_radius=0)
        self._scroll_body.grid(row=1, column=0, sticky="nsew")

        self._footer_frame = ctk.CTkFrame(self, fg_color=PALETTE["bg"], corner_radius=0)
        self._footer_frame.grid(row=2, column=0, sticky="ew")

    @property
    def body_frame(self) -> ctk.CTkScrollableFrame:
        """Área central rolável onde os cards e tabelas da view devem ser adicionados."""
        return self._scroll_body

    @property
    def is_task_running(self) -> bool:
        return self._runner.is_running or self._poll_job is not None

    def cleanup_runner(self) -> None:
        self._cancel_poll()
        self._runner.cleanup()

    def build_header(self, title: str, subtitle: str, help_title: str, help_text: str) -> None:
        """Renderiza título, botão de ajuda e subtítulo fixos no topo da view."""
        header = ctk.CTkFrame(self._header_frame, fg_color="transparent")
        header.pack(fill="x", padx=SPACING["page_pad"], pady=(18, 4))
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
            self._header_frame,
            text=subtitle,
            font=FONTS["subtitle"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=SPACING["page_pad"], pady=(0, 10))

    def create_card(self, parent: Any | None = None) -> ctk.CTkFrame:
        """Cria um cartão padronizado com borda sutil no corpo rolável."""
        target = self._scroll_body if parent is None else parent
        card = ctk.CTkFrame(
            target,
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
        compact: bool = False,
    ) -> ctk.CTkFrame:
        """Adiciona rótulo + campo de texto + botão para escolher arquivo."""
        label_pad = (6, 2) if compact else (10, 4)
        ctk.CTkLabel(parent, text=label, font=FONTS["body_bold"], text_color=PALETTE["text"]).pack(
            anchor="w", padx=16, pady=label_pad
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
        """Adiciona rótulo + campo de texto + botão para escolher pasta."""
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
        """Cria o espaço reservado (oculto até haver erro) para o ErrorCard fixo no rodapé."""
        if self._error_slot is not None:
            return self._error_slot
        slot = ctk.CTkFrame(self._footer_frame, fg_color="transparent", height=0)
        self._error_slot = slot
        return slot

    def build_progress_panel(self) -> ProgressPanel:
        """Cria o painel padronizado de progresso com cancelamento fixo no rodapé."""
        panel = ProgressPanel(self._footer_frame, on_cancel=self._runner.cancel)
        panel.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 12))
        self._progress = panel
        return panel

    def build_action_bar(
        self,
        *,
        run_text: str,
        on_run: Callable[[], None],
        open_text: str = "Abrir pasta de saída",
        run_width: int = 185,
        open_width: int = 165,
        run_initially_disabled: bool = True,
        initial_hint: str = "",
        with_status_label: bool = False,
        with_progress: bool = True,
    ) -> ctk.CTkFrame:
        """Cria barra fixa de ações, dica de pré-requisito, slot de erro e painel de progresso."""
        if self._error_slot is None:
            self.build_error_slot()

        sep = ctk.CTkFrame(self._footer_frame, height=1, fg_color=PALETTE["border"])
        sep.pack(fill="x", padx=SPACING["page_pad"], pady=(4, 8))
        self._footer_sep = sep

        action_row = ctk.CTkFrame(self._footer_frame, fg_color="transparent")
        action_row.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 8 if with_progress else 12))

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

        left_info = ctk.CTkFrame(action_row, fg_color="transparent")
        left_info.pack(side="left", fill="x", expand=True, padx=(0, 10))

        if with_status_label:
            self._status_lbl = ctk.CTkLabel(
                left_info,
                text="",
                font=FONTS["small"],
                text_color=PALETTE["success_fg"],
                anchor="w",
            )
            self._status_lbl.pack(side="left", padx=(0, 10))

        self._hint_lbl = ctk.CTkLabel(
            left_info,
            text=initial_hint,
            font=FONTS["small"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        )
        self._hint_lbl.pack(side="left", fill="x", expand=True)

        if with_progress:
            self.build_progress_panel()
        return action_row

    def set_action_ready(self, ready: bool, reason: str = "") -> None:
        """Padroniza habilitação do botão principal com dica clara do que falta preencher."""
        if self._run_btn is not None:
            self._run_btn.configure(state="normal" if ready else "disabled")
        if self._hint_lbl is not None:
            self._hint_lbl.configure(text="" if ready else reason)

    def clear_error(self) -> None:
        if self._error_widget is not None:
            self._error_widget.destroy()
            self._error_widget = None
        if self._error_slot is not None and self._error_slot.winfo_manager():
            self._error_slot.pack_forget()

    def show_error(self, err: FriendlyError, on_retry: Callable[[], None] | None = None) -> None:
        self.clear_error()
        if self._error_slot is None:
            self.build_error_slot()
        if self._error_slot is None:
            return
        if self._footer_sep is not None and self._footer_sep.winfo_manager() == "pack":
            self._error_slot.pack(fill="x", padx=SPACING["page_pad"], pady=(6, 4), before=self._footer_sep)
        else:
            self._error_slot.pack(fill="x", padx=SPACING["page_pad"], pady=(6, 4))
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

    def _notify_running(self, running: bool) -> None:
        if self._on_running_change is not None:
            self._on_running_change(running)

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

        self._notify_running(True)
        self._poll_job = self.after(self.POLL_INTERVAL_MS, self._poll_runner)

    def _handle_terminal_event(self, event: TaskEvent) -> None:
        self._cancel_poll()
        self._runner.cleanup()
        self._notify_running(False)
        if event.kind == "done" and self._on_task_done is not None:
            self._on_task_done(event.payload)
        elif event.kind == "error" and self._on_task_error is not None:
            self._on_task_error(event.payload)
        elif event.kind == "cancelled":
            msg = event.message or "Operação cancelada pelo usuário."
            if self._on_task_cancelled is not None:
                self._on_task_cancelled(msg)
            elif self._progress is not None:
                self._progress.finish(msg, ok=False, cancelled=True)

    def _poll_runner(self) -> None:
        self._poll_job = None
        if not self.winfo_exists():
            self._runner.cleanup()
            self._notify_running(False)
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
