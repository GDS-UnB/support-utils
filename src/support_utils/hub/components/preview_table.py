"""Tabela minimalista de previa de DataFrame baseada em ttk.Treeview."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any

import customtkinter as ctk
import pandas as pd

from support_utils.hub.theme import NativeFontRegistry


class PreviewTable(ctk.CTkFrame):
    """Exibe rapidamente as primeiras linhas de uma tabela sem poluir a interface."""

    def __init__(self, master: Any, height: int = 6) -> None:
        super().__init__(master, fg_color="transparent")
        self._tree = ttk.Treeview(self, style="Support.Treeview", show="headings", height=height)
        x_scroll = ttk.Scrollbar(self, orient="horizontal", command=self._tree.xview)
        y_scroll = ttk.Scrollbar(self, orient="vertical", command=self._tree.yview)
        self._tree.configure(xscrollcommand=x_scroll.set, yscrollcommand=y_scroll.set)

        self._tree.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

    def load_dataframe(self, df: pd.DataFrame, max_rows: int = 20) -> None:
        self._tree.delete(*self._tree.get_children())
        cols = [str(c) for c in df.columns]
        self._tree["columns"] = cols
        scale = NativeFontRegistry.current_scale()
        for col in cols:
            self._tree.heading(col, text=col)
            raw_w = min(max(len(col) * 10 + 24, 110), 260)
            self._tree.column(col, width=round(raw_w * scale), anchor=tk.W)
        for pos, row in enumerate(df.head(max_rows).itertuples(index=False, name=None)):
            self._tree.insert("", "end", iid=str(pos), values=[str(v) for v in row])

    def bind_row_double_click(self, callback: Any) -> None:
        """Dispara callback(row_pos) ao dar duplo clique em uma linha da tabela."""

        def _on_double(_event: Any) -> None:
            selection = self._tree.selection()
            if not selection:
                return
            iid = selection[0]
            if str(iid).isdigit():
                callback(int(iid))

        self._tree.bind("<Double-1>", _on_double, add="+")
