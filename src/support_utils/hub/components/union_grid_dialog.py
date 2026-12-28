"""Dialogo expandido com rolagem horizontal e vertical para editar todos os arquivos do UNION."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from support_utils.hub.components.help_drawer import Tooltip
from support_utils.hub.presenters import UnionPresenter
from support_utils.hub.theme import FONTS, PALETTE


def build_position_controls(
    parent: Any,
    *,
    pos: int,
    total_positions: int,
    final_name: str,
    existing_headers: list[str],
    on_remove: Callable[[int], None],
    on_move: Callable[[int, int], None],
    on_name_change: Callable[[int, str], None],
    order_width: int = 48,
    name_width: int = 190,
    btn_width: int = 26,
    del_width: int = 28,
) -> None:
    """Renderiza controles fixos a esquerda (remover, subir, descer, ordem e nome final)."""
    btn_del = ctk.CTkButton(
        parent,
        text="✕",
        width=del_width,
        height=26,
        fg_color=PALETTE["error_bg"],
        text_color=PALETTE["error_fg"],
        hover_color="#FECACA",
        command=lambda p=pos: on_remove(p),
    )
    btn_del.pack(side="left", padx=(2, 1))
    Tooltip(btn_del, "Remover esta posicao (coluna final)")

    btn_up = ctk.CTkButton(
        parent,
        text="↑",
        width=btn_width,
        height=26,
        fg_color=PALETTE["neutral_bg"],
        text_color=PALETTE["text"],
        hover_color="#CBD5E1",
        state="normal" if pos > 0 else "disabled",
        command=lambda p=pos: on_move(p, -1),
    )
    btn_up.pack(side="left", padx=1)
    Tooltip(btn_up, "Mover coluna uma posicao acima")

    btn_dn = ctk.CTkButton(
        parent,
        text="↓",
        width=btn_width,
        height=26,
        fg_color=PALETTE["neutral_bg"],
        text_color=PALETTE["text"],
        hover_color="#CBD5E1",
        state="normal" if pos < total_positions - 1 else "disabled",
        command=lambda p=pos: on_move(p, 1),
    )
    btn_dn.pack(side="left", padx=(1, 3))
    Tooltip(btn_dn, "Mover coluna uma posicao abaixo")

    ctk.CTkLabel(parent, text=f"#{pos + 1}", font=FONTS["body_bold"], width=order_width).pack(
        side="left", padx=2
    )
    name_var = ctk.StringVar(value=final_name)
    name_var.trace_add("write", lambda *_a, p=pos, v=name_var: on_name_change(p, v.get()))
    ctk.CTkComboBox(parent, variable=name_var, values=existing_headers, width=name_width).pack(
        side="left", padx=4
    )


class UnionGridEditorDialog(ctk.CTkToplevel):
    """Tela dedicada ao Passo 2 exibindo todas as planilhas lado a lado sem limite visual."""

    BLANK_LABEL = "[Em branco]"

    def __init__(
        self,
        master: Any,
        presenter: UnionPresenter,
        on_close: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self._presenter = presenter
        self._on_close = on_close

        self.title("Editor Expandido — Alinhamento de Todas as Planilhas")
        self.geometry("1080x660")
        self.minsize(820, 480)
        self.configure(fg_color=PALETTE["bg"])
        self.transient(master)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _e: self._close())

        top = ctk.CTkFrame(self, fg_color=PALETTE["surface"], corner_radius=0)
        top.pack(fill="x")
        self._summary_lbl = ctk.CTkLabel(
            top,
            text="",
            font=FONTS["body_bold"],
            text_color=PALETTE["primary"],
        )
        self._summary_lbl.pack(side="left", padx=18, pady=12)

        ctk.CTkButton(
            top,
            text="Concluir e voltar",
            width=145,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            command=self._close,
        ).pack(side="right", padx=(6, 18), pady=10)
        ctk.CTkButton(
            top,
            text="+ Adicionar posicao",
            width=140,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=self._add_position,
        ).pack(side="right", padx=6, pady=10)
        ctk.CTkButton(
            top,
            text="Auto-alinhar parecidas",
            width=165,
            fg_color=PALETTE["accent"],
            hover_color="#1D4ED8",
            command=self._auto_align,
        ).pack(side="right", padx=6, pady=10)

        ctk.CTkLabel(
            self,
            text="Role horizontal e verticalmente para inspecionar e ajustar todas as planilhas selecionadas.",
            font=FONTS["small"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=18, pady=(8, 4))

        container = ctk.CTkFrame(
            self, fg_color=PALETTE["surface"], border_color=PALETTE["border"], border_width=1
        )
        container.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        self._canvas = tk.Canvas(container, bg=PALETTE["surface"], highlightthickness=0)
        self._v_scroll = tk.Scrollbar(container, orient="vertical", command=self._canvas.yview)
        self._h_scroll = tk.Scrollbar(container, orient="horizontal", command=self._canvas.xview)
        self._canvas.configure(yscrollcommand=self._v_scroll.set, xscrollcommand=self._h_scroll.set)

        self._canvas.grid(row=0, column=0, sticky="nsew")
        self._v_scroll.grid(row=0, column=1, sticky="ns")
        self._h_scroll.grid(row=1, column=0, sticky="ew")

        self._grid_inner = ctk.CTkFrame(self._canvas, fg_color=PALETTE["surface"])
        self._window_id = self._canvas.create_window((0, 0), window=self._grid_inner, anchor="nw")
        self._grid_inner.bind(
            "<Configure>",
            lambda _e: self._canvas.configure(scrollregion=self._canvas.bbox("all")),
        )

        self._rebuild_grid()

    def _close(self) -> None:
        if self._on_close is not None:
            self._on_close()
        self.destroy()

    def _auto_align(self) -> None:
        self._presenter.auto_align()
        self._rebuild_grid()

    def _add_position(self) -> None:
        self._presenter.add_column_position()
        self._rebuild_grid()

    def _remove_position(self, pos: int) -> None:
        self._presenter.remove_column_position(pos)
        self._rebuild_grid()

    def _move_position(self, pos: int, direction: int) -> None:
        self._presenter.move_column_position(pos, direction)
        self._rebuild_grid()

    def _build_header(self, ok_tables: list[Any]) -> None:
        hdr = ctk.CTkFrame(self._grid_inner, fg_color=PALETTE["bg"], corner_radius=6)
        hdr.pack(fill="x", padx=10, pady=(10, 4))
        ctk.CTkLabel(hdr, text="Acoes", font=FONTS["small"], width=94).pack(side="left", padx=4)
        ctk.CTkLabel(hdr, text="Ordem", font=FONTS["small"], width=48).pack(side="left", padx=4)
        ctk.CTkLabel(hdr, text="Nome final (escolha ou digite)", font=FONTS["small"], width=190).pack(
            side="left", padx=4
        )
        for tbl in ok_tables:
            key = tbl.label or tbl.path.name
            lbl = ctk.CTkLabel(hdr, text=key[:22], font=FONTS["small"], width=155)
            lbl.pack(side="left", padx=4)
            Tooltip(lbl, f"{key}\n{tbl.path}\n{tbl.row_count} linha(s)")

    def _build_row(
        self,
        pos: int,
        final_name: str,
        total_positions: int,
        ok_tables: list[Any],
        existing_headers: list[str],
    ) -> None:
        row_f = ctk.CTkFrame(self._grid_inner, fg_color="transparent")
        row_f.pack(fill="x", padx=10, pady=2)

        build_position_controls(
            row_f,
            pos=pos,
            total_positions=total_positions,
            final_name=final_name,
            existing_headers=existing_headers,
            on_remove=self._remove_position,
            on_move=self._move_position,
            on_name_change=self._presenter.set_final_column_name,
        )

        for tbl in ok_tables:
            key = tbl.label or tbl.path.name
            bindings = self._presenter.state.file_bindings.get(key, [])
            cur = bindings[pos] if pos < len(bindings) else None
            col_var = ctk.StringVar(value=cur if cur else self.BLANK_LABEL)
            ctk.CTkComboBox(
                row_f,
                variable=col_var,
                values=[self.BLANK_LABEL, *tbl.headers],
                width=155,
                state="readonly",
                command=lambda val, fn=key, p=pos: self._presenter.set_file_binding(
                    fn, p, None if val == self.BLANK_LABEL else val
                ),
            ).pack(side="left", padx=4)

    def _rebuild_grid(self) -> None:
        for child in self._grid_inner.winfo_children():
            child.destroy()

        ok_tables = [t for t in self._presenter.state.tables if not t.error]
        total_pos = len(self._presenter.state.final_columns)
        self._summary_lbl.configure(text=f"{len(ok_tables)} planilha(s)  |  {total_pos} coluna(s) final(is)")
        if not ok_tables:
            ctk.CTkLabel(
                self._grid_inner,
                text="Nenhum arquivo valido carregado.",
                text_color=PALETTE["text_muted"],
            ).pack(anchor="w", padx=16, pady=12)
            return

        existing_headers = self._presenter.all_existing_headers()
        self._build_header(ok_tables)
        for pos, final_name in enumerate(self._presenter.state.final_columns):
            self._build_row(pos, final_name, total_pos, ok_tables, existing_headers)
        self._grid_inner.update_idletasks()
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))
