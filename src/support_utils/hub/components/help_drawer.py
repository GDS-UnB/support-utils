"""Ajuda contextual (? Ajuda) e tooltips (Nielsen #10)."""

from __future__ import annotations

import tkinter as tk
from typing import Any

import customtkinter as ctk

from support_utils.hub.theme import FONTS, PALETTE, NativeFontRegistry


class Tooltip:
    """Tooltip discreto exibido ao passar o mouse sobre um componente."""

    def __init__(self, widget: Any, text: str) -> None:
        self._widget = widget
        self._text = text
        self._tip_win: tk.Toplevel | None = None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")

    def _show(self, _event: Any = None) -> None:
        if self._tip_win is not None or not self._text:
            return
        win = tk.Toplevel(self._widget)
        win.wm_overrideredirect(True)
        label = tk.Label(
            win,
            text=self._text,
            background="#0F172A",
            foreground="#FFFFFF",
            relief="flat",
            padx=8,
            pady=4,
            font=NativeFontRegistry.font("tooltip"),
            wraplength=round(280 * NativeFontRegistry.current_scale()),
            justify="left",
        )
        label.pack()
        win.update_idletasks()

        tip_w = win.winfo_reqwidth()
        tip_h = win.winfo_reqheight()
        screen_w = self._widget.winfo_screenwidth()
        screen_h = self._widget.winfo_screenheight()

        wx = self._widget.winfo_rootx()
        wy = self._widget.winfo_rooty()
        wh = self._widget.winfo_height()

        x = wx + 18
        y = wy + wh + 4
        if x + tip_w > screen_w - 8:
            x = max(8, screen_w - tip_w - 8)
        if y + tip_h > screen_h - 8:
            y = max(8, wy - tip_h - 4)

        win.wm_geometry(f"+{x}+{y}")
        self._tip_win = win

    def _hide(self, _event: Any = None) -> None:
        if self._tip_win is not None:
            self._tip_win.destroy()
            self._tip_win = None


class HelpDialog(ctk.CTkToplevel):
    """Janela limpa de ajuda contextual explicando objetivo, passos e dicas da tela."""

    def __init__(self, master: Any, title: str, body: str) -> None:
        super().__init__(master)
        self.title(f"Ajuda — {title}")
        self.geometry("540x400")
        self.configure(fg_color=PALETTE["bg"])
        self.transient(master)
        self.grab_set()

        frame = ctk.CTkFrame(self, fg_color=PALETTE["surface"], corner_radius=12)
        frame.pack(fill="both", expand=True, padx=18, pady=18)

        ctk.CTkLabel(
            frame,
            text=title,
            font=FONTS["section"],
            text_color=PALETTE["primary"],
            anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 8))

        box = ctk.CTkTextbox(frame, font=FONTS["body"], fg_color=PALETTE["bg"])
        box.pack(fill="both", expand=True, padx=18, pady=(0, 12))
        box.insert("1.0", body)
        box.configure(state="disabled")

        ctk.CTkButton(
            frame,
            text="Entendi",
            command=self.destroy,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            width=120,
        ).pack(anchor="e", padx=18, pady=(0, 16))
