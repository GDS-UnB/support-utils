"""Tela minimalista para UNION vertical posicional (seleção cumulativa, deduplicação e prévia)."""

from __future__ import annotations

import contextlib
import functools
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk
import pandas as pd

from support_utils.hub.components import PreviewTable, Tooltip, UnionGridEditorDialog
from support_utils.hub.components.union_grid_dialog import (
    RowDragController,
    build_order_cell,
    build_remove_button,
)
from support_utils.hub.presenters import FriendlyError, UnionPresenter
from support_utils.hub.theme import FONTS, PALETTE, NativeFontRegistry
from support_utils.hub.views.base_view import BaseModuleView


class UnionView(BaseModuleView):
    """Permite acumular planilhas, alinhar colunas por ordem, remover duplicadas e exportar."""

    BLANK_LABEL = "[Em branco]"
    INLINE_PAGE_SIZE = 3
    PREVIEW_DEBOUNCE_MS = 300

    def __init__(
        self,
        master: Any,
        on_running_change: Callable[[bool], None] | None = None,
    ) -> None:
        super().__init__(master, on_running_change=on_running_change)
        self._presenter = UnionPresenter()
        self._preset_labels = self._presenter.available_presets()
        self._label_to_preset = {lbl: key for key, lbl in self._preset_labels.items()}
        self._page_offset = 0
        self._files_drawer_open = False
        self._preview_job: str | None = None

        self.build_header(
            title="Juntar Planilhas",
            subtitle="Empilhe várias tabelas (estilo Power BI) escolhendo quais colunas unir e seus nomes finais.",
            help_title="Juntar Planilhas (UNION estilo Power BI)",
            help_text=(
                "1. Adicione quantos arquivos CSV ou XLSX desejar (pode somar pastas diferentes).\n"
                "   • Clique em 'Ver arquivos' para conferir ou remover um arquivo específico.\n"
                "2. Na grade, cada linha (1, 2...) representa uma coluna final do arquivo unido.\n"
                "   • 'Auto-alinhar parecidas' combina nomes, abreviações (ex.: 'Mat.' / 'Dt. Nasc.') e perfil dos dados.\n"
                "   • Para reordenar, arraste a alça '⋮⋮' ou escolha/digite o número na coluna 'Ordem'.\n"
                "   • Para remover uma posição, clique no '✕' fixo à direita (use 'Desfazer' se precisar recuperar).\n"
                "   • Use 'Expandir grade' para inspecionar todos os arquivos lado a lado.\n"
                "3. No Passo 3, escolha formato, pasta de saída e conferências opcionais."
            ),
        )

        self._build_step1()
        self._build_step2()
        self._build_step3()
        self.build_action_bar(
            run_text="Unificar planilhas",
            on_run=self._execute,
            run_width=170,
            open_width=170,
            initial_hint="Selecione pelo menos uma planilha válida para continuar.",
        )

    def _build_step1(self) -> None:
        step1 = self.create_card()
        ctk.CTkLabel(
            step1, text="Passo 1 — Selecione as planilhas (.csv / .xlsx)", font=FONTS["body_bold"]
        ).pack(anchor="w", padx=16, pady=(12, 6))
        s1_btns = ctk.CTkFrame(step1, fg_color="transparent")
        s1_btns.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkButton(s1_btns, text="Adicionar arquivos", command=self._pick_files, width=145).pack(
            side="left", padx=(0, 8)
        )
        ctk.CTkButton(
            s1_btns,
            text="Adicionar pasta",
            command=self._pick_folder,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            width=135,
        ).pack(side="left", padx=(0, 8))
        self._clear_files_btn = ctk.CTkButton(
            s1_btns,
            text="Limpar",
            command=self._clear_files,
            fg_color="transparent",
            border_width=1,
            border_color=PALETTE["border"],
            text_color=PALETTE["text_muted"],
            hover_color=PALETTE["error_bg"],
            width=74,
            state="disabled",
        )
        self._clear_files_btn.pack(side="left", padx=(0, 8))
        self._toggle_files_btn = ctk.CTkButton(
            s1_btns,
            text="Ver arquivos (0)",
            command=self._toggle_files_drawer,
            fg_color="transparent",
            text_color=PALETTE["accent"],
            hover_color=PALETTE["info_bg"],
            width=125,
            state="disabled",
        )
        self._toggle_files_btn.pack(side="right")
        self._files_summary_lbl = ctk.CTkLabel(
            s1_btns,
            text="Nenhum arquivo selecionado.",
            text_color=PALETTE["text_muted"],
            font=FONTS["small"],
        )
        self._files_summary_lbl.pack(side="left", padx=6)

        self._files_drawer = ctk.CTkFrame(step1, fg_color=PALETTE["bg"], corner_radius=8)

    def _build_step2(self) -> None:
        step2 = self.create_card()
        ctk.CTkLabel(
            step2,
            text="Passo 2 — Alinhamento por ordem e nome final das colunas",
            font=FONTS["body_bold"],
        ).pack(anchor="w", padx=16, pady=(12, 6))

        s2_tools = ctk.CTkFrame(step2, fg_color="transparent")
        s2_tools.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkButton(
            s2_tools,
            text="Auto-alinhar parecidas",
            width=160,
            command=self._auto_align,
            fg_color=PALETTE["accent"],
            hover_color="#1D4ED8",
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            s2_tools,
            text="+ Adicionar posição",
            width=145,
            command=self._add_position,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
        ).pack(side="left", padx=(0, 6))
        self._undo_btn = ctk.CTkButton(
            s2_tools,
            text="Desfazer",
            width=92,
            command=self._undo,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            state="disabled",
        )
        self._undo_btn.pack(side="left")
        self._expand_btn = ctk.CTkButton(
            s2_tools,
            text="Expandir grade",
            width=160,
            command=self._open_expanded_grid,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            state="disabled",
        )
        self._expand_btn.pack(side="right")

        self._pager_bar = ctk.CTkFrame(step2, fg_color="transparent", height=0)

        self._grid_container = ctk.CTkFrame(step2, fg_color="transparent")
        self._grid_container.pack(fill="x", padx=16, pady=(0, 10))
        self._drag_ctrl = RowDragController(self._grid_container, self._reorder_position)
        ctk.CTkLabel(
            self._grid_container,
            text="Adicione arquivos no Passo 1 para montar a grade de colunas.",
            text_color=PALETTE["text_muted"],
            font=FONTS["small"],
        ).pack(anchor="w", pady=8)

        prev_row = ctk.CTkFrame(step2, fg_color="transparent")
        prev_row.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkButton(
            prev_row,
            text="Atualizar prévia",
            width=130,
            command=self._refresh_preview,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
        ).pack(side="left")
        ctk.CTkLabel(
            prev_row,
            text="A prévia é atualizada automaticamente ao alterar nomes ou opções.",
            font=FONTS["small"],
            text_color=PALETTE["text_muted"],
        ).pack(side="left", padx=10)
        self._preview = PreviewTable(step2, height=5)
        self._preview.pack(fill="x", padx=16, pady=(0, 12))

    def _build_step3(self) -> None:
        step3 = self.create_card()
        self._out_var = ctk.StringVar()
        self._out_var.trace_add("write", lambda *_: self._refresh_run_button())
        self.add_dir_picker_row(
            step3,
            "Passo 3 — Saída e conferências opcionais",
            self._out_var,
            placeholder="Pasta onde salvar o arquivo consolidado...",
        )

        row1 = ctk.CTkFrame(step3, fg_color="transparent")
        row1.pack(fill="x", padx=16, pady=(10, 4))
        self._format_var = ctk.StringVar(value="xlsx")
        ctk.CTkLabel(row1, text="Formato:", font=FONTS["small"]).pack(side="left", padx=(0, 6))
        ctk.CTkComboBox(
            row1, variable=self._format_var, values=["xlsx", "csv", "ambos"], width=95, state="readonly"
        ).pack(side="left", padx=(0, 18))
        self._origin_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            row1,
            text="Incluir coluna ORIGEM",
            variable=self._origin_var,
            command=lambda: self._schedule_preview_refresh(120),
        ).pack(side="left", padx=(0, 18))
        self._dedup_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            row1,
            text="Remover linhas duplicadas",
            variable=self._dedup_var,
            command=self._sync_step3_visibility,
        ).pack(side="left", padx=(0, 8))
        self._dedup_col_var = ctk.StringVar(value="")
        self._dedup_col_lbl = ctk.CTkLabel(row1, text="por:", font=FONTS["small"])
        self._dedup_col_combo = ctk.CTkComboBox(
            row1, variable=self._dedup_col_var, values=[], width=140, state="readonly"
        )

        row2 = ctk.CTkFrame(step3, fg_color="transparent")
        row2.pack(fill="x", padx=16, pady=(4, 12))
        ctk.CTkLabel(row2, text="Conferir coluna:", font=FONTS["small"]).pack(side="left", padx=(0, 6))
        self._preset_var = ctk.StringVar(value="Sem conferência")
        ctk.CTkComboBox(
            row2,
            variable=self._preset_var,
            values=["Sem conferência", *self._preset_labels.values()],
            width=235,
            state="readonly",
            command=lambda _v: self._sync_step3_visibility(),
        ).pack(side="left", padx=(0, 10))
        self._val_col_var = ctk.StringVar(value="")
        self._val_col_lbl = ctk.CTkLabel(row2, text="na coluna:", font=FONTS["small"])
        self._val_col_combo = ctk.CTkComboBox(
            row2, variable=self._val_col_var, values=[], width=160, state="readonly"
        )
        self._sync_step3_visibility()

    def _sync_step3_visibility(self) -> None:
        if self._dedup_var.get():
            self._dedup_col_lbl.pack(side="left", padx=(0, 4))
            self._dedup_col_combo.pack(side="left")
        else:
            self._dedup_col_lbl.pack_forget()
            self._dedup_col_combo.pack_forget()

        if self._preset_var.get() != "Sem conferência":
            self._val_col_lbl.pack(side="left", padx=(0, 4))
            self._val_col_combo.pack(side="left")
        else:
            self._val_col_lbl.pack_forget()
            self._val_col_combo.pack_forget()

    def _toggle_files_drawer(self) -> None:
        self._files_drawer_open = not self._files_drawer_open
        if self._files_drawer_open:
            self._render_files_drawer()
            self._files_drawer.pack(fill="x", padx=16, pady=(0, 10))
        else:
            self._files_drawer.pack_forget()

    def _render_files_drawer(self) -> None:
        for child in self._files_drawer.winfo_children():
            child.destroy()
        for tbl in self._presenter.state.tables:
            key = tbl.label or tbl.path.name
            row = ctk.CTkFrame(self._files_drawer, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=2)
            status = f"ERRO: {tbl.error}" if tbl.error else f"{tbl.row_count} linha(s)"
            color = PALETTE["error_fg"] if tbl.error else PALETTE["text"]
            ctk.CTkLabel(
                row, text=f"{key}  ({status})", font=FONTS["small"], text_color=color, anchor="w"
            ).pack(side="left", fill="x", expand=True)
            btn = ctk.CTkButton(
                row,
                text="✕",
                width=26,
                height=22,
                fg_color="transparent",
                text_color=PALETTE["text_muted"],
                hover_color=PALETTE["error_bg"],
                command=functools.partial(self._remove_file, key),
            )
            btn.pack(side="right")
            Tooltip(btn, "Remover este arquivo da lista")

    def _refresh_files_summary(self) -> None:
        tables = self._presenter.state.tables
        ok_count = sum(1 for t in tables if not t.error)
        err_count = sum(1 for t in tables if t.error)
        if not tables:
            msg = "Nenhum arquivo selecionado."
            color = PALETTE["text_muted"]
        else:
            msg = f"{ok_count} arquivo(s) lido(s)"
            if err_count:
                msg += f" ({err_count} com erro)"
            color = PALETTE["success_fg"] if err_count == 0 else PALETTE["warning_fg"]
        self._files_summary_lbl.configure(text=msg, text_color=color)
        self._clear_files_btn.configure(state="normal" if tables else "disabled")
        self._toggle_files_btn.configure(
            text=f"Ver arquivos ({len(tables)})",
            state="normal" if tables else "disabled",
        )
        if self._files_drawer_open:
            if tables:
                self._render_files_drawer()
            else:
                self._files_drawer_open = False
                self._files_drawer.pack_forget()

    def _pick_files(self) -> None:
        chosen = filedialog.askopenfilenames(
            title="Adicionar planilhas para unir",
            filetypes=[("Planilhas CSV/Excel", "*.csv *.xlsx *.xlsm")],
        )
        if chosen:
            self._add_paths([Path(p) for p in chosen])

    def _pick_folder(self) -> None:
        folder = filedialog.askdirectory(title="Adicionar pasta com planilhas")
        if not folder:
            return
        paths = sorted(
            p
            for p in Path(folder).iterdir()
            if p.is_file() and not p.name.startswith("~$") and p.suffix.lower() in {".csv", ".xlsx", ".xlsm"}
        )
        if paths:
            self._add_paths(paths)
            if not self._out_var.get().strip():
                self._out_var.set(str(Path(folder) / "consolidado_output"))

    def _add_paths(self, paths: list[Path]) -> None:
        self.clear_error()
        self._presenter.add_files(paths)
        if self._presenter.state.tables and not self._out_var.get().strip():
            self._out_var.set(str(self._presenter.state.tables[0].path.parent / "consolidado_output"))
        self._page_offset = 0
        self._refresh_files_summary()
        self._rebuild_grid()
        self._refresh_preview()
        self._refresh_run_button()

    def _remove_file(self, label: str) -> None:
        if self._presenter.remove_file(label):
            self._refresh_files_summary()
            self._rebuild_grid()
            self._refresh_preview()
            self._refresh_run_button()

    def _clear_files(self) -> None:
        self._presenter.clear_files()
        self._page_offset = 0
        self._refresh_files_summary()
        self._rebuild_grid()
        self._preview.load_dataframe(pd.DataFrame())
        self._refresh_run_button()

    def _auto_align(self) -> None:
        self._presenter.auto_align()
        self._rebuild_grid()
        self._refresh_preview()

    def _add_position(self) -> None:
        self._presenter.add_column_position()
        self._rebuild_grid()

    def _remove_position(self, pos: int) -> None:
        self._presenter.remove_column_position(pos)
        self._rebuild_grid()
        self._refresh_preview()

    def _shift_page(self, delta: int) -> None:
        ok_count = sum(1 for t in self._presenter.state.tables if not t.error)
        max_offset = max(0, ok_count - self.INLINE_PAGE_SIZE)
        self._page_offset = max(0, min(max_offset, self._page_offset + delta))
        self._rebuild_grid()

    def _open_expanded_grid(self) -> None:
        def _after_close() -> None:
            self._rebuild_grid()
            self._refresh_preview()
            self._refresh_run_button()

        UnionGridEditorDialog(self, self._presenter, on_close=_after_close)

    def _render_pager(self, ok_count: int) -> list[Any]:
        for child in self._pager_bar.winfo_children():
            child.destroy()
        ok_tables = [t for t in self._presenter.state.tables if not t.error]
        if ok_count <= self.INLINE_PAGE_SIZE:
            if self._pager_bar.winfo_manager():
                self._pager_bar.pack_forget()
            self._page_offset = 0
            return ok_tables

        if not self._pager_bar.winfo_manager():
            self._pager_bar.pack(fill="x", padx=16, pady=(0, 4), before=self._grid_container)

        max_offset = max(0, ok_count - self.INLINE_PAGE_SIZE)
        self._page_offset = max(0, min(max_offset, self._page_offset))
        start = self._page_offset
        end = min(ok_count, start + self.INLINE_PAGE_SIZE)

        ctk.CTkLabel(
            self._pager_bar,
            text=f"Mostrando arquivos {start + 1}–{end} de {ok_count}",
            font=FONTS["small"],
            text_color=PALETTE["text_muted"],
        ).pack(side="left")
        ctk.CTkButton(
            self._pager_bar,
            text="Próximo ▶",
            width=90,
            height=24,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            state="normal" if end < ok_count else "disabled",
            command=lambda: self._shift_page(self.INLINE_PAGE_SIZE),
        ).pack(side="right", padx=(4, 0))
        ctk.CTkButton(
            self._pager_bar,
            text="◀ Anterior",
            width=90,
            height=24,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            state="normal" if start > 0 else "disabled",
            command=lambda: self._shift_page(-self.INLINE_PAGE_SIZE),
        ).pack(side="right")
        return ok_tables[start:end]

    def _reorder_position(self, from_pos: int, to_pos: int) -> None:
        if self._presenter.reorder_column_position(from_pos, to_pos):
            self._rebuild_grid()
            self._refresh_preview()

    def _undo(self) -> None:
        if self._presenter.undo():
            self._rebuild_grid()
            self._refresh_preview()
            self._refresh_run_button()

    @staticmethod
    def _configure_inline_columns(frame: ctk.CTkFrame, num_files: int) -> None:
        scale = NativeFontRegistry.current_scale()
        frame.grid_columnconfigure(0, minsize=round(84 * scale), weight=0)
        frame.grid_columnconfigure(1, minsize=round(130 * scale), weight=2)
        for i in range(num_files):
            frame.grid_columnconfigure(2 + i, minsize=round(105 * scale), weight=1)
        frame.grid_columnconfigure(2 + num_files, minsize=round(34 * scale), weight=0)

    def _build_inline_header(self, visible_tables: list[Any]) -> None:
        hdr = ctk.CTkFrame(self._grid_container, fg_color=PALETTE["bg"], corner_radius=6)
        hdr.pack(fill="x", pady=(0, 4))
        self._configure_inline_columns(hdr, len(visible_tables))
        ctk.CTkLabel(hdr, text="Ordem", font=FONTS["small"], anchor="w").grid(
            row=0, column=0, sticky="w", padx=(8, 4), pady=5
        )
        ctk.CTkLabel(hdr, text="Nome final", font=FONTS["small"], anchor="w").grid(
            row=0, column=1, sticky="ew", padx=4, pady=5
        )
        for idx, tbl in enumerate(visible_tables):
            key = tbl.label or tbl.path.name
            lbl = ctk.CTkLabel(hdr, text=key[:18], font=FONTS["small"], anchor="w")
            lbl.grid(row=0, column=2 + idx, sticky="ew", padx=4, pady=5)
            Tooltip(lbl, f"{key}\n{tbl.row_count} linha(s)")
        ctk.CTkLabel(hdr, text="", width=30).grid(row=0, column=2 + len(visible_tables), padx=(2, 4))

    def _build_inline_row(
        self,
        pos: int,
        final_name: str,
        total_pos: int,
        visible_tables: list[Any],
        existing_headers: list[str],
    ) -> None:
        row_f = ctk.CTkFrame(self._grid_container, fg_color="transparent")
        row_f.pack(fill="x", pady=2)
        self._configure_inline_columns(row_f, len(visible_tables))

        order_cell, handle = build_order_cell(
            row_f,
            pos=pos,
            total_positions=total_pos,
            on_reorder=self._reorder_position,
        )
        order_cell.grid(row=0, column=0, sticky="w", padx=(4, 4), pady=2)

        name_var = ctk.StringVar(value=final_name)
        name_var.trace_add("write", lambda *_a, p=pos, v=name_var: self._on_final_name_change(p, v.get()))
        ctk.CTkComboBox(row_f, variable=name_var, values=existing_headers, height=26).grid(
            row=0, column=1, sticky="ew", padx=4, pady=2
        )

        for idx, tbl in enumerate(visible_tables):
            key = tbl.label or tbl.path.name
            bindings = self._presenter.state.file_bindings.get(key, [])
            cur = bindings[pos] if pos < len(bindings) else None
            col_var = ctk.StringVar(value=cur if cur else self.BLANK_LABEL)
            ctk.CTkComboBox(
                row_f,
                variable=col_var,
                values=[self.BLANK_LABEL, *tbl.headers],
                height=26,
                state="readonly",
                command=lambda val, fn=key, p=pos: self._on_binding_change(fn, p, val),
            ).grid(row=0, column=2 + idx, sticky="ew", padx=4, pady=2)

        build_remove_button(row_f, pos=pos, on_remove=self._remove_position).grid(
            row=0, column=2 + len(visible_tables), sticky="e", padx=(2, 4), pady=2
        )
        self._drag_ctrl.register_row(pos, [row_f], handle)

    def _sync_column_combos(self) -> None:
        cols = list(self._presenter.state.final_columns)
        self._val_col_combo.configure(values=cols)
        self._dedup_col_combo.configure(values=cols)
        if cols and self._val_col_var.get() not in cols:
            self._val_col_var.set(cols[0])
        if cols and self._dedup_col_var.get() not in cols:
            self._dedup_col_var.set(cols[0])

    def _rebuild_grid(self) -> None:
        self._drag_ctrl.clear()
        for child in self._grid_container.winfo_children():
            child.destroy()

        ok_tables = [t for t in self._presenter.state.tables if not t.error]
        self._undo_btn.configure(state="normal" if self._presenter.can_undo else "disabled")
        self._expand_btn.configure(
            text=f"Expandir grade ({len(ok_tables)} arq.)" if ok_tables else "Expandir grade",
            state="normal" if ok_tables else "disabled",
        )
        if not ok_tables:
            self._render_pager(0)
            ctk.CTkLabel(
                self._grid_container,
                text="Nenhum arquivo válido carregado.",
                text_color=PALETTE["text_muted"],
            ).pack(anchor="w", pady=6)
            return

        visible_tables = self._render_pager(len(ok_tables))
        existing_headers = self._presenter.all_existing_headers()
        self._sync_column_combos()
        self._build_inline_header(visible_tables)
        total_pos = len(self._presenter.state.final_columns)
        for pos, final_name in enumerate(self._presenter.state.final_columns):
            self._build_inline_row(pos, final_name, total_pos, visible_tables, existing_headers)

    def _on_final_name_change(self, pos: int, value: str) -> None:
        self._presenter.set_final_column_name(pos, value)
        self._sync_column_combos()
        self._refresh_run_button()
        self._schedule_preview_refresh()

    def _on_binding_change(self, filename: str, pos: int, value: str) -> None:
        self._presenter.set_file_binding(filename, pos, None if value == self.BLANK_LABEL else value)
        self._refresh_preview()

    def _schedule_preview_refresh(self, delay_ms: int | None = None) -> None:
        if self._preview_job is not None:
            with contextlib.suppress(tk.TclError):
                self.after_cancel(self._preview_job)
        ms = self.PREVIEW_DEBOUNCE_MS if delay_ms is None else delay_ms
        self._preview_job = self.after(ms, self._run_debounced_preview)

    def _run_debounced_preview(self) -> None:
        self._preview_job = None
        if self._presenter.state.final_columns:
            self._refresh_preview()

    def _refresh_preview(self) -> None:
        try:
            if not self._presenter.state.final_columns:
                return
            preview_df = self._presenter.build_preview(include_origin=self._origin_var.get())
            self._preview.load_dataframe(preview_df, max_rows=10)
            self.clear_error()
        except Exception as exc:
            self.show_error(
                FriendlyError(
                    what_happened=str(exc),
                    how_to_fix="Ajuste os nomes finais das colunas no Passo 2 para continuar.",
                )
            )

    def _refresh_run_button(self) -> None:
        err = self._presenter.validate_before_run(self._out_var.get())
        self.set_action_ready(err is None, err or "")

    def _execute(self) -> None:
        self.clear_error()
        if self._run_btn is not None:
            self._run_btn.configure(state="disabled")
        if self._open_btn is not None:
            self._open_btn.configure(state="disabled")

        out_dir = self._out_var.get()
        fmt = self._format_var.get()
        include_origin = self._origin_var.get()
        preset_key = self._label_to_preset.get(self._preset_var.get(), "")
        val_col = self._val_col_var.get()
        rm_dup = self._dedup_var.get()
        dedup_col = self._dedup_col_var.get()

        def _work(on_progress: Any, cancel_event: Any) -> Any:
            return self._presenter.execute(
                output_dir=out_dir,
                output_format=fmt,
                include_origin=include_origin,
                validation_preset=preset_key,
                validation_column=val_col,
                remove_duplicates=rm_dup,
                dedup_column=dedup_col,
                on_progress=on_progress,
                cancel_event=cancel_event,
            )

        self.run_background_task(
            start_message="Unificando planilhas...",
            thread_fn=_work,
            on_done=self._on_done,
            on_error=self._on_error,
            on_cancelled=self._on_cancelled,
        )

    def _on_cancelled(self, message: str) -> None:
        self._refresh_run_button()
        if self._progress is not None:
            self._progress.finish(message, ok=False, cancelled=True)

    def _on_done(self, payload: Any) -> None:
        result, written = payload
        self._refresh_run_button()
        if written:
            self._last_output = str(written[0].parent)
            if self._open_btn is not None:
                self._open_btn.configure(state="normal")
        if self._progress is not None:
            self._progress.finish(
                f"Concluído! {len(result.valid_df)} válida(s), {len(result.invalid_df)} com inconformidade, "
                f"{len(result.duplicates_df)} duplicada(s) removida(s).",
                ok=True,
            )

    def _on_error(self, err: FriendlyError) -> None:
        self._refresh_run_button()
        if self._progress is not None:
            self._progress.finish("Falha na unificação.", ok=False)
        self.show_error(err, on_retry=self._execute)
