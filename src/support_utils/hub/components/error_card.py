"""ErrorCard estruturado (Nielsen #9): O que aconteceu / Como resolver / Ações diretas."""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from support_utils.hub.presenters.base import FriendlyError
from support_utils.hub.theme import FONTS, PALETTE


class ErrorCard(ctk.CTkFrame):
    """Exibe erros de forma humana, com ação direta e cópia de diagnóstico técnico."""

    def __init__(
        self,
        master: Any,
        error: FriendlyError,
        on_retry: Callable[[], None] | None = None,
        on_dismiss: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(
            master,
            fg_color=PALETTE["error_bg"],
            border_color=PALETTE["error_fg"],
            border_width=1,
            corner_radius=10,
        )
        self._error = error
        self._copy_btn: ctk.CTkButton | None = None
        self._copy_reset_job: str | None = None

        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=12)

        ctk.CTkLabel(
            inner,
            text=f"O que aconteceu: {error.what_happened}",
            font=FONTS["body_bold"],
            text_color=PALETTE["error_fg"],
            anchor="w",
            wraplength=700,
            justify="left",
        ).pack(fill="x")

        ctk.CTkLabel(
            inner,
            text=f"Como resolver: {error.how_to_fix}",
            font=FONTS["body"],
            text_color=PALETTE["text"],
            anchor="w",
            wraplength=700,
            justify="left",
        ).pack(fill="x", pady=(4, 10))

        btn_row = ctk.CTkFrame(inner, fg_color="transparent")
        btn_row.pack(fill="x")

        if on_retry is not None:
            ctk.CTkButton(
                btn_row,
                text="Tentar novamente",
                command=on_retry,
                fg_color=PALETTE["error_fg"],
                hover_color="#7F1D1D",
                width=140,
            ).pack(side="left", padx=(0, 8))

        if error.technical_details:
            self._copy_btn = ctk.CTkButton(
                btn_row,
                text="Copiar diagnóstico técnico",
                command=self._copy_details,
                fg_color=PALETTE["surface"],
                text_color=PALETTE["text"],
                border_color=PALETTE["border"],
                border_width=1,
                hover_color=PALETTE["neutral_bg"],
                width=195,
            )
            self._copy_btn.pack(side="left", padx=(0, 8))

        if on_dismiss is not None:
            ctk.CTkButton(
                btn_row,
                text="Fechar aviso",
                command=on_dismiss,
                fg_color="transparent",
                text_color=PALETTE["error_fg"],
                hover_color="#FECACA",
                width=110,
            ).pack(side="right")

    def _restore_copy_label(self) -> None:
        self._copy_reset_job = None
        if self._copy_btn is not None:
            with contextlib.suppress(tk.TclError):
                self._copy_btn.configure(
                    text="Copiar diagnóstico técnico",
                    text_color=PALETTE["text"],
                )

    def _copy_details(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self._error.technical_details)
        if self._copy_btn is not None:
            if self._copy_reset_job is not None:
                with contextlib.suppress(tk.TclError):
                    self.after_cancel(self._copy_reset_job)
            self._copy_btn.configure(text="✓ Copiado!", text_color=PALETTE["success_fg"])
            self._copy_reset_job = self.after(2000, self._restore_copy_label)
