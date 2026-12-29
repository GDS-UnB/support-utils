"""Painel de progresso com etapa atual, botao Cancelar e log recolhivel (Nielsen #1 e #3)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from support_utils.hub.theme import FONTS, PALETTE


class ProgressPanel(ctk.CTkFrame):
    """Mostra o andamento real de operacoes sem congelar a tela (com modo indeterminado)."""

    def __init__(self, master: Any, on_cancel: Callable[[], None] | None = None) -> None:
        super().__init__(
            master,
            fg_color=PALETTE["surface"],
            border_color=PALETTE["border"],
            border_width=1,
            corner_radius=10,
        )
        self._on_cancel = on_cancel
        self._log_visible = False
        self._indeterminate = False

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(10, 4))

        self._status_lbl = ctk.CTkLabel(
            header,
            text="Pronto para iniciar.",
            font=FONTS["body_bold"],
            text_color=PALETTE["text"],
            anchor="w",
        )
        self._status_lbl.pack(side="left", fill="x", expand=True)

        self._cancel_btn = ctk.CTkButton(
            header,
            text="Cancelar",
            command=self._handle_cancel,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            width=90,
            state="disabled",
        )
        self._cancel_btn.pack(side="right")

        self._bar = ctk.CTkProgressBar(self, progress_color=PALETTE["accent"])
        self._bar.set(0.0)
        self._bar.pack(fill="x", padx=14, pady=(4, 6))

        toggle_row = ctk.CTkFrame(self, fg_color="transparent")
        toggle_row.pack(fill="x", padx=14, pady=(0, 8))
        self._toggle_btn = ctk.CTkButton(
            toggle_row,
            text="Mostrar detalhes do andamento",
            command=self._toggle_log,
            fg_color="transparent",
            text_color=PALETTE["text_muted"],
            hover_color=PALETTE["neutral_bg"],
            height=24,
            font=FONTS["small"],
        )
        self._toggle_btn.pack(side="left")

        self._log_box = ctk.CTkTextbox(self, height=90, font=FONTS["mono"])

    def _stop_indeterminate(self) -> None:
        if self._indeterminate:
            self._bar.stop()
            self._bar.configure(mode="determinate")
            self._indeterminate = False

    def _clear_log(self) -> None:
        self._log_box.configure(state="normal")
        self._log_box.delete("1.0", "end")
        self._log_box.configure(state="disabled")

    def _handle_cancel(self) -> None:
        if self._on_cancel is not None:
            self._cancel_btn.configure(state="disabled")
            self._status_lbl.configure(text="Cancelando operação...", text_color=PALETTE["warning_fg"])
            self._on_cancel()

    def _toggle_log(self) -> None:
        if self._log_visible:
            self._log_box.pack_forget()
            self._toggle_btn.configure(text="Mostrar detalhes do andamento")
            self._log_visible = False
        else:
            self._log_box.pack(fill="x", padx=14, pady=(0, 10))
            self._toggle_btn.configure(text="Ocultar detalhes do andamento")
            self._log_visible = True

    def start(self, message: str = "Processando...") -> None:
        self._clear_log()
        self._stop_indeterminate()
        self._status_lbl.configure(text=message, text_color=PALETTE["primary"])
        self._bar.configure(mode="indeterminate")
        self._bar.start()
        self._indeterminate = True
        self._cancel_btn.configure(state="normal")
        self._append_log(message)

    def append_log_only(self, message: str) -> None:
        """Registra mensagem intermediaria no log sem repintar a barra (coalescing)."""
        if message:
            self._append_log(message)

    def update_progress(self, step: int, total: int, message: str, *, log: bool = True) -> None:
        if total > 0 and step > 0:
            self._stop_indeterminate()
            frac = max(0.0, min(1.0, step / total))
            self._bar.set(frac)
            pct = int(round(frac * 100))
            self._status_lbl.configure(text=f"{pct}% — {message}", text_color=PALETTE["primary"])
        else:
            self._status_lbl.configure(text=message, text_color=PALETTE["primary"])
        if log and message:
            self._append_log(message)

    def finish(self, message: str, ok: bool = True, *, cancelled: bool = False) -> None:
        self._stop_indeterminate()
        self._bar.set(1.0 if ok else 0.0)
        if cancelled:
            color = PALETTE["warning_fg"]
        elif ok:
            color = PALETTE["success_fg"]
        else:
            color = PALETTE["error_fg"]
        self._status_lbl.configure(text=message, text_color=color)
        self._cancel_btn.configure(state="disabled")
        self._append_log(message)

    def _append_log(self, text: str) -> None:
        self._log_box.configure(state="normal")
        self._log_box.insert("end", f"{text}\n")
        self._log_box.see("end")
        self._log_box.configure(state="disabled")
