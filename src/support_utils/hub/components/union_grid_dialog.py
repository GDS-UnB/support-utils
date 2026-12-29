"""Componentes compartilhados e editor expandido (3 paineis sincronizados) do Passo 2 do UNION."""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Any

import customtkinter as ctk

from support_utils.hub.components.help_drawer import Tooltip
from support_utils.hub.presenters import UnionPresenter, parse_order_input
from support_utils.hub.theme import FONTS, PALETTE, NativeFontRegistry

HEADER_HEIGHT = 34
ROW_HEIGHT = 36
LEFT_PANE_WIDTH = 286
RIGHT_PANE_WIDTH = 44


class RowDragController:
    """Gerencia Drag-and-Drop vertical por alca (⋮⋮) com indicador visual sem reconstruir widgets."""

    def __init__(
        self,
        indicator_host: Any,
        on_reorder: Callable[[int, int], None],
    ) -> None:
        self._host = indicator_host
        self._on_reorder = on_reorder
        self._rows: list[tuple[int, list[Any]]] = []
        self._source_pos: int | None = None
        self._target_pos: int | None = None
        self._indicator: tk.Frame | None = None

    def clear(self) -> None:
        self._hide_indicator()
        self._rows.clear()
        self._source_pos = None
        self._target_pos = None

    def register_row(self, pos: int, row_widgets: list[Any], handle_widget: Any) -> None:
        """Registra os frames de uma linha e vincula os eventos de arraste na alca ⋮⋮."""
        self._rows.append((pos, row_widgets))
        handle_widget.bind("<ButtonPress-1>", lambda e, p=pos: self._on_press(e, p), add="+")
        handle_widget.bind("<B1-Motion>", self._on_motion, add="+")
        handle_widget.bind("<ButtonRelease-1>", self._on_release, add="+")

    def _set_row_bg(self, pos: int, color: str) -> None:
        for row_pos, widgets in self._rows:
            if row_pos != pos:
                continue
            for widget in widgets:
                with contextlib.suppress(tk.TclError):
                    widget.configure(fg_color=color)

    def _compute_target_pos(self, y_root: int) -> tuple[int, int]:
        if not self._rows:
            return 0, 0
        ordered = sorted(self._rows, key=lambda item: item[0])
        for pos, widgets in ordered:
            ref = widgets[0]
            top = ref.winfo_rooty()
            mid = top + ref.winfo_height() // 2
            if y_root < mid:
                return pos, top - self._host.winfo_rooty()
        last_pos, last_widgets = ordered[-1]
        last_ref = last_widgets[0]
        bottom_y = last_ref.winfo_rooty() + last_ref.winfo_height() - self._host.winfo_rooty()
        return last_pos, bottom_y

    def _show_indicator(self, rel_y: int) -> None:
        if self._indicator is None:
            self._indicator = tk.Frame(self._host, bg=PALETTE["accent"], height=2)
        clamped_y = max(0, rel_y)
        self._indicator.place(x=0, y=clamped_y, relwidth=1.0, height=2)
        self._indicator.lift()

    def _hide_indicator(self) -> None:
        if self._indicator is not None:
            with contextlib.suppress(tk.TclError):
                self._indicator.place_forget()

    def _on_press(self, event: Any, pos: int) -> None:
        _ = event
        self._source_pos = pos
        self._target_pos = pos
        self._set_row_bg(pos, PALETTE["info_bg"])

    def _on_motion(self, event: Any) -> None:
        if self._source_pos is None:
            return
        target, rel_y = self._compute_target_pos(event.y_root)
        self._target_pos = target
        self._show_indicator(rel_y)

    def _on_release(self, _event: Any) -> None:
        src = self._source_pos
        dst = self._target_pos
        self._source_pos = None
        self._target_pos = None
        self._hide_indicator()
        if src is not None:
            self._set_row_bg(src, "transparent")
        if src is not None and dst is not None and src != dst:
            self._on_reorder(src, dst)


def build_order_cell(
    parent: Any,
    *,
    pos: int,
    total_positions: int,
    on_reorder: Callable[[int, int], None],
    combo_width: int = 58,
) -> tuple[ctk.CTkFrame, ctk.CTkLabel]:
    """Cria celula de Ordem combinando alca Drag-and-Drop (⋮⋮) e ComboBox numerico editavel."""
    cell = ctk.CTkFrame(parent, fg_color="transparent")
    handle = ctk.CTkLabel(
        cell,
        text="⋮⋮",
        width=18,
        font=("Segoe UI", 13, "bold"),
        text_color=PALETTE["text_muted"],
        cursor="fleur",
    )
    handle.pack(side="left", padx=(0, 2))
    Tooltip(handle, "Arraste para reordenar esta coluna")

    order_var = ctk.StringVar(value=str(pos + 1))

    def _commit(raw_value: str) -> None:
        target = parse_order_input(raw_value, total_positions)
        if target is None:
            order_var.set(str(pos + 1))
            return
        if target != pos:
            on_reorder(pos, target)

    order_cb = ctk.CTkComboBox(
        cell,
        variable=order_var,
        values=[str(i) for i in range(1, total_positions + 1)],
        width=combo_width,
        height=26,
        state="normal",
        command=_commit,
    )
    order_cb.pack(side="left")
    Tooltip(order_cb, f"Escolha ou digite o número da ordem final (1 a {total_positions})")

    entry = getattr(order_cb, "_entry", None)
    if entry is not None:
        entry.bind("<Return>", lambda _e: _commit(order_var.get()), add="+")
        entry.bind("<FocusOut>", lambda _e: _commit(order_var.get()), add="+")
    return cell, handle


def build_remove_button(
    parent: Any,
    *,
    pos: int,
    on_remove: Callable[[int], None],
    width: int = 28,
) -> ctk.CTkButton:
    """Cria botao discreto de exclusao que se destaca apenas no hover."""
    btn = ctk.CTkButton(
        parent,
        text="✕",
        width=width,
        height=26,
        fg_color="transparent",
        border_width=1,
        border_color=PALETTE["border"],
        text_color=PALETTE["text_muted"],
        hover_color=PALETTE["error_bg"],
        command=lambda p=pos: on_remove(p),
    )
    Tooltip(btn, "Remover esta posição (coluna final)")
    return btn


class UnionGridEditorDialog(ctk.CTkToplevel):
    """Editor expandido em 3 paineis sincronizados: Ordem+Nome fixos | Arquivos | ✕ fixo."""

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

        self._build_topbar()

        ctk.CTkLabel(
            self,
            text="Arraste '⋮⋮' ou escolha/digite o número em 'Ordem' para reordenar. "
            "Role horizontalmente no centro para ver todas as planilhas; o '✕' permanece sempre visível à direita.",
            font=FONTS["small"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=18, pady=(8, 4))

        self._build_panes()
        self._drag_ctrl = RowDragController(self._left_inner, self._reorder_position)
        self._rebuild_grid()

    def _build_topbar(self) -> None:
        top = ctk.CTkFrame(self, fg_color=PALETTE["surface"], corner_radius=0)
        top.pack(fill="x")
        self._summary_lbl = ctk.CTkLabel(top, text="", font=FONTS["body_bold"], text_color=PALETTE["primary"])
        self._summary_lbl.pack(side="left", padx=18, pady=12)

        ctk.CTkButton(
            top,
            text="Concluir e voltar",
            width=140,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            command=self._close,
        ).pack(side="right", padx=(6, 18), pady=10)
        self._undo_btn = ctk.CTkButton(
            top,
            text="Desfazer",
            width=95,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            state="disabled",
            command=self._undo,
        )
        self._undo_btn.pack(side="right", padx=6, pady=10)
        ctk.CTkButton(
            top,
            text="+ Adicionar posição",
            width=145,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=self._add_position,
        ).pack(side="right", padx=6, pady=10)
        ctk.CTkButton(
            top,
            text="Auto-alinhar parecidas",
            width=160,
            fg_color=PALETTE["accent"],
            hover_color="#1D4ED8",
            command=self._auto_align,
        ).pack(side="right", padx=6, pady=10)

    def _build_panes(self) -> None:
        container = ctk.CTkFrame(
            self, fg_color=PALETTE["surface"], border_color=PALETTE["border"], border_width=1
        )
        container.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(1, weight=1)

        scale = NativeFontRegistry.current_scale()
        self._left_canvas = tk.Canvas(
            container, bg=PALETTE["surface"], width=round(LEFT_PANE_WIDTH * scale), highlightthickness=0
        )
        self._center_canvas = tk.Canvas(container, bg=PALETTE["surface"], highlightthickness=0)
        self._right_canvas = tk.Canvas(
            container, bg=PALETTE["surface"], width=round(RIGHT_PANE_WIDTH * scale), highlightthickness=0
        )

        self._v_scroll = tk.Scrollbar(container, orient="vertical", command=self._yview_all)
        self._h_scroll = tk.Scrollbar(container, orient="horizontal", command=self._center_canvas.xview)
        self._left_canvas.configure(yscrollcommand=self._v_scroll.set)
        self._center_canvas.configure(yscrollcommand=self._v_scroll.set, xscrollcommand=self._h_scroll.set)
        self._right_canvas.configure(yscrollcommand=self._v_scroll.set)

        self._left_canvas.grid(row=0, column=0, sticky="ns")
        self._center_canvas.grid(row=0, column=1, sticky="nsew")
        self._right_canvas.grid(row=0, column=2, sticky="ns")
        self._v_scroll.grid(row=0, column=3, sticky="ns")
        self._h_scroll.grid(row=1, column=1, sticky="ew")

        self._left_inner = ctk.CTkFrame(self._left_canvas, fg_color=PALETTE["surface"])
        self._center_inner = ctk.CTkFrame(self._center_canvas, fg_color=PALETTE["surface"])
        self._right_inner = ctk.CTkFrame(self._right_canvas, fg_color=PALETTE["surface"])

        self._left_canvas.create_window((0, 0), window=self._left_inner, anchor="nw")
        self._center_canvas.create_window((0, 0), window=self._center_inner, anchor="nw")
        self._right_canvas.create_window((0, 0), window=self._right_inner, anchor="nw")

        for inner in (self._left_inner, self._center_inner, self._right_inner):
            inner.bind("<Configure>", lambda _e: self._sync_scrollregions())

        self.bind("<MouseWheel>", self._on_mousewheel, add="+")
        self.bind("<Shift-MouseWheel>", self._on_shift_mousewheel, add="+")

    def _yview_all(self, *args: Any) -> None:
        self._left_canvas.yview(*args)
        self._center_canvas.yview(*args)
        self._right_canvas.yview(*args)

    def _on_mousewheel(self, event: Any) -> None:
        delta = -1 if event.delta > 0 else 1
        self._left_canvas.yview_scroll(delta, "units")
        self._center_canvas.yview_scroll(delta, "units")
        self._right_canvas.yview_scroll(delta, "units")

    def _on_shift_mousewheel(self, event: Any) -> None:
        delta = -1 if event.delta > 0 else 1
        self._center_canvas.xview_scroll(delta, "units")

    def _sync_scrollregions(self) -> None:
        for canvas in (self._left_canvas, self._center_canvas, self._right_canvas):
            bbox = canvas.bbox("all")
            if bbox:
                canvas.configure(scrollregion=bbox)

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

    def _reorder_position(self, from_pos: int, to_pos: int) -> None:
        if self._presenter.reorder_column_position(from_pos, to_pos):
            self._rebuild_grid()

    def _undo(self) -> None:
        if self._presenter.undo():
            self._rebuild_grid()

    def _build_headers(self, ok_tables: list[Any]) -> None:
        left_h = ctk.CTkFrame(
            self._left_inner, fg_color=PALETTE["bg"], height=HEADER_HEIGHT, width=LEFT_PANE_WIDTH
        )
        left_h.pack(fill="x", pady=(6, 4))
        left_h.pack_propagate(False)
        ctk.CTkLabel(left_h, text="Ordem", font=FONTS["small"], width=82).pack(side="left", padx=(6, 4))
        ctk.CTkLabel(left_h, text="Nome final (escolha ou digite)", font=FONTS["small"], width=186).pack(
            side="left", padx=2
        )

        center_h = ctk.CTkFrame(self._center_inner, fg_color=PALETTE["bg"], height=HEADER_HEIGHT)
        center_h.pack(fill="x", pady=(6, 4))
        for tbl in ok_tables:
            key = tbl.label or tbl.path.name
            lbl = ctk.CTkLabel(center_h, text=key[:22], font=FONTS["small"], width=155, height=HEADER_HEIGHT)
            lbl.pack(side="left", padx=4)
            Tooltip(lbl, f"{key}\n{tbl.path}\n{tbl.row_count} linha(s)")

        right_h = ctk.CTkFrame(
            self._right_inner, fg_color=PALETTE["bg"], height=HEADER_HEIGHT, width=RIGHT_PANE_WIDTH
        )
        right_h.pack(fill="x", pady=(6, 4))
        right_h.pack_propagate(False)

    def _build_row(
        self,
        pos: int,
        final_name: str,
        total_positions: int,
        ok_tables: list[Any],
        existing_headers: list[str],
    ) -> None:
        left_r = ctk.CTkFrame(
            self._left_inner, fg_color="transparent", height=ROW_HEIGHT, width=LEFT_PANE_WIDTH
        )
        left_r.pack(fill="x", pady=1)
        left_r.pack_propagate(False)
        order_cell, handle = build_order_cell(
            left_r,
            pos=pos,
            total_positions=total_positions,
            on_reorder=self._reorder_position,
        )
        order_cell.pack(side="left", padx=(6, 4))
        name_var = ctk.StringVar(value=final_name)
        name_var.trace_add(
            "write", lambda *_a, p=pos, v=name_var: self._presenter.set_final_column_name(p, v.get())
        )
        ctk.CTkComboBox(left_r, variable=name_var, values=existing_headers, width=186, height=26).pack(
            side="left", padx=2
        )

        center_r = ctk.CTkFrame(self._center_inner, fg_color="transparent", height=ROW_HEIGHT)
        center_r.pack(fill="x", pady=1)
        for tbl in ok_tables:
            key = tbl.label or tbl.path.name
            bindings = self._presenter.state.file_bindings.get(key, [])
            cur = bindings[pos] if pos < len(bindings) else None
            col_var = tk.StringVar(value=cur if cur else self.BLANK_LABEL)
            combo = ttk.Combobox(
                center_r,
                textvariable=col_var,
                values=[self.BLANK_LABEL, *tbl.headers],
                width=22,
                state="readonly",
                style="Support.TCombobox",
                font=NativeFontRegistry.font("combo"),
            )

            def _on_select(_event: Any, fn: str = key, p: int = pos, v: tk.StringVar = col_var) -> None:
                val = v.get()
                self._presenter.set_file_binding(fn, p, None if val == self.BLANK_LABEL else val)

            combo.bind("<<ComboboxSelected>>", _on_select)
            combo.pack(side="left", padx=4, pady=6)

        right_r = ctk.CTkFrame(
            self._right_inner, fg_color="transparent", height=ROW_HEIGHT, width=RIGHT_PANE_WIDTH
        )
        right_r.pack(fill="x", pady=1)
        right_r.pack_propagate(False)
        build_remove_button(right_r, pos=pos, on_remove=self._remove_position).pack(padx=8, pady=5)
        self._drag_ctrl.register_row(pos, [left_r, center_r, right_r], handle)

    def _rebuild_grid(self) -> None:
        self._drag_ctrl.clear()
        for inner in (self._left_inner, self._center_inner, self._right_inner):
            for child in inner.winfo_children():
                child.destroy()

        ok_tables = [t for t in self._presenter.state.tables if not t.error]
        total_pos = len(self._presenter.state.final_columns)
        self._summary_lbl.configure(text=f"{len(ok_tables)} planilha(s)  |  {total_pos} coluna(s) final(is)")
        self._undo_btn.configure(state="normal" if self._presenter.can_undo else "disabled")
        if not ok_tables:
            ctk.CTkLabel(
                self._center_inner,
                text="Nenhum arquivo valido carregado.",
                text_color=PALETTE["text_muted"],
            ).pack(anchor="w", padx=16, pady=12)
            return

        existing_headers = self._presenter.all_existing_headers()
        self._build_headers(ok_tables)
        for pos, final_name in enumerate(self._presenter.state.final_columns):
            self._build_row(pos, final_name, total_pos, ok_tables, existing_headers)
        for inner in (self._left_inner, self._center_inner, self._right_inner):
            inner.update_idletasks()
        self._sync_scrollregions()
