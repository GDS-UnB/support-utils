"""Tela minimalista para UNION vertical posicional (estilo PowerBI)."""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from support_utils.hub.components import PreviewTable, Tooltip, UnionGridEditorDialog
from support_utils.hub.presenters import FriendlyError, UnionPresenter
from support_utils.hub.theme import FONTS, PALETTE
from support_utils.hub.views.base_view import BaseModuleView


class UnionView(BaseModuleView):
    """Permite escolher multiplas tabelas, alinhar colunas por ordem e definir nomes finais."""

    BLANK_LABEL = "[Em branco]"
    INLINE_PAGE_SIZE = 3

    def __init__(self, master: Any) -> None:
        super().__init__(master)
        self._presenter = UnionPresenter()
        self._preset_labels = self._presenter.available_presets()
        self._label_to_preset = {lbl: key for key, lbl in self._preset_labels.items()}
        self._page_offset = 0

        self.build_header(
            title="Juntar Planilhas (UNION estilo PowerBI)",
            subtitle="Empilhe varias tabelas (1a coluna com 1a, 2a com 2a) e escolha o nome final de cada coluna.",
            help_title="Juntar Planilhas (UNION estilo PowerBI)",
            help_text=(
                "1. Escolha todos os arquivos CSV ou XLSX que serao empilhados (sem limite fixo de arquivos).\n"
                "2. Na grade, cada linha (#1, #2...) representa uma coluna final do arquivo unido.\n"
                "   • 'Auto-alinhar parecidas' combina nomes, abreviacoes (ex: 'Mat.' / 'Dt. Nasc.') e perfil dos dados.\n"
                "   • Use '✕' para remover uma posicao e '↑'/'↓' para mudar a ordem (fixos a esquerda).\n"
                "   • Se houver mais de 3 arquivos, navegue com '◀ / ▶' ou clique em 'Expandir grade' para ver todos lado a lado.\n"
                "   • Em 'Nome final', escolha um nome existente ou digite um novo. Use '[Em branco]' se o arquivo nao tiver a coluna.\n"
                "3. Clique em 'Unificar planilhas'. Os arquivos originais nunca sao alterados."
            ),
        )

        # Passo 1: Selecao de arquivos
        step1 = self.create_card()
        ctk.CTkLabel(
            step1, text="Passo 1 — Selecione as planilhas (.csv / .xlsx)", font=FONTS["body_bold"]
        ).pack(anchor="w", padx=16, pady=(12, 6))
        s1_btns = ctk.CTkFrame(step1, fg_color="transparent")
        s1_btns.pack(fill="x", padx=16, pady=(0, 10))
        ctk.CTkButton(s1_btns, text="Escolher arquivos", command=self._pick_files, width=140).pack(
            side="left", padx=(0, 8)
        )
        ctk.CTkButton(
            s1_btns,
            text="Escolher pasta inteira",
            command=self._pick_folder,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            width=160,
        ).pack(side="left", padx=(0, 8))
        self._files_summary_lbl = ctk.CTkLabel(
            s1_btns, text="Nenhum arquivo selecionado.", text_color=PALETTE["text_muted"], font=FONTS["small"]
        )
        self._files_summary_lbl.pack(side="left", padx=8)

        # Passo 2: Grade de alinhamento posicional
        step2 = self.create_card()
        s2_head = ctk.CTkFrame(step2, fg_color="transparent")
        s2_head.pack(fill="x", padx=16, pady=(12, 6))
        ctk.CTkLabel(
            s2_head,
            text="Passo 2 — Alinhamento por ordem e nome final das colunas",
            font=FONTS["body_bold"],
        ).pack(side="left")
        ctk.CTkButton(
            s2_head,
            text="+ Adicionar posicao",
            width=135,
            command=self._add_position,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            s2_head,
            text="Auto-alinhar parecidas",
            width=155,
            command=self._auto_align,
            fg_color=PALETTE["accent"],
            hover_color="#1D4ED8",
        ).pack(side="right", padx=(6, 0))
        self._expand_btn = ctk.CTkButton(
            s2_head,
            text="Expandir grade",
            width=150,
            command=self._open_expanded_grid,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            state="disabled",
        )
        self._expand_btn.pack(side="right")

        self._pager_bar = ctk.CTkFrame(step2, fg_color="transparent")
        self._pager_bar.pack(fill="x", padx=16, pady=(0, 4))

        self._grid_container = ctk.CTkFrame(step2, fg_color="transparent")
        self._grid_container.pack(fill="x", padx=16, pady=(0, 10))
        ctk.CTkLabel(
            self._grid_container,
            text="Selecione arquivos no Passo 1 para montar a grade de colunas.",
            text_color=PALETTE["text_muted"],
            font=FONTS["small"],
        ).pack(anchor="w", pady=8)

        prev_row = ctk.CTkFrame(step2, fg_color="transparent")
        prev_row.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkButton(
            prev_row,
            text="Atualizar previa",
            width=130,
            command=self._refresh_preview,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
        ).pack(side="left")
        self._preview = PreviewTable(step2, height=5)
        self._preview.pack(fill="x", padx=16, pady=(0, 12))

        # Passo 3: Conferencia opcional e saida
        step3 = self.create_card()
        self._out_var = ctk.StringVar()
        self._out_var.trace_add("write", lambda *_: self._refresh_run_button())
        self.add_dir_picker_row(
            step3,
            "Passo 3 — Saida e conferencias opcionais",
            self._out_var,
            placeholder="Pasta onde salvar o arquivo...",
        )

        opt_row = ctk.CTkFrame(step3, fg_color="transparent")
        opt_row.pack(fill="x", padx=16, pady=(10, 12))
        self._format_var = ctk.StringVar(value="xlsx")
        ctk.CTkLabel(opt_row, text="Formato:", font=FONTS["small"]).pack(side="left", padx=(0, 6))
        ctk.CTkComboBox(
            opt_row, variable=self._format_var, values=["xlsx", "csv", "ambos"], width=95, state="readonly"
        ).pack(side="left", padx=(0, 16))
        self._origin_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(opt_row, text="Incluir coluna ORIGEM", variable=self._origin_var).pack(
            side="left", padx=(0, 16)
        )
        ctk.CTkLabel(opt_row, text="Conferir coluna:", font=FONTS["small"]).pack(side="left", padx=(0, 6))
        self._preset_var = ctk.StringVar(value="Sem conferencia")
        ctk.CTkComboBox(
            opt_row,
            variable=self._preset_var,
            values=["Sem conferencia", *self._preset_labels.values()],
            width=210,
            state="readonly",
        ).pack(side="left", padx=(0, 8))
        self._val_col_var = ctk.StringVar(value="")
        self._val_col_combo = ctk.CTkComboBox(opt_row, variable=self._val_col_var, values=[], width=140)
        self._val_col_combo.pack(side="left")

        self.build_action_bar(
            run_text="Unificar planilhas",
            on_run=self._execute,
            run_width=170,
            open_width=170,
        )

    def _pick_files(self) -> None:
        chosen = filedialog.askopenfilenames(
            title="Selecione as planilhas para unir",
            filetypes=[("Planilhas CSV/Excel", "*.csv *.xlsx *.xlsm")],
        )
        if chosen:
            self._load_paths([Path(p) for p in chosen])

    def _pick_folder(self) -> None:
        folder = filedialog.askdirectory(title="Selecione a pasta com as planilhas")
        if not folder:
            return
        paths = sorted(
            p
            for p in Path(folder).iterdir()
            if p.is_file() and not p.name.startswith("~$") and p.suffix.lower() in {".csv", ".xlsx", ".xlsm"}
        )
        if paths:
            self._load_paths(paths)
            if not self._out_var.get().strip():
                self._out_var.set(str(Path(folder) / "consolidado_output"))

    def _load_paths(self, paths: list[Path]) -> None:
        self.clear_error()
        loaded = self._presenter.load_files(paths)
        ok_count = sum(1 for t in loaded if not t.error)
        err_count = sum(1 for t in loaded if t.error)
        msg = f"{ok_count} arquivo(s) lido(s)"
        if err_count:
            msg += f" ({err_count} com erro)"
        self._files_summary_lbl.configure(
            text=msg, text_color=PALETTE["success_fg"] if err_count == 0 else PALETTE["warning_fg"]
        )
        if loaded and not self._out_var.get().strip():
            self._out_var.set(str(loaded[0].path.parent / "consolidado_output"))
        self._page_offset = 0
        self._rebuild_grid()
        self._refresh_preview()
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

    def _move_position(self, pos: int, direction: int) -> None:
        self._presenter.move_column_position(pos, direction)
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
            self._page_offset = 0
            return ok_tables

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
            text="Proximo ▶",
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

    def _rebuild_grid(self) -> None:
        for child in self._grid_container.winfo_children():
            child.destroy()

        ok_tables = [t for t in self._presenter.state.tables if not t.error]
        self._expand_btn.configure(
            text=f"Expandir grade ({len(ok_tables)} arq.)" if ok_tables else "Expandir grade",
            state="normal" if ok_tables else "disabled",
        )
        if not ok_tables:
            self._render_pager(0)
            ctk.CTkLabel(
                self._grid_container,
                text="Nenhum arquivo valido carregado.",
                text_color=PALETTE["text_muted"],
            ).pack(anchor="w", pady=6)
            return

        visible_tables = self._render_pager(len(ok_tables))
        existing_headers = self._presenter.all_existing_headers()
        self._val_col_combo.configure(values=list(self._presenter.state.final_columns))
        if self._presenter.state.final_columns and not self._val_col_var.get():
            self._val_col_var.set(self._presenter.state.final_columns[0])

        hdr = ctk.CTkFrame(self._grid_container, fg_color=PALETTE["bg"], corner_radius=6)
        hdr.pack(fill="x", pady=(0, 4))
        ctk.CTkLabel(hdr, text="Acoes", font=FONTS["small"], width=88).pack(side="left", padx=2)
        ctk.CTkLabel(hdr, text="Ordem", font=FONTS["small"], width=44).pack(side="left", padx=2)
        ctk.CTkLabel(hdr, text="Nome final (escolha ou digite)", font=FONTS["small"], width=165).pack(
            side="left", padx=4
        )
        for tbl in visible_tables:
            key = tbl.label or tbl.path.name
            lbl = ctk.CTkLabel(hdr, text=key[:18], font=FONTS["small"], width=130)
            lbl.pack(side="left", padx=4)
            Tooltip(lbl, f"{key}\n{tbl.row_count} linha(s)")

        total_pos = len(self._presenter.state.final_columns)
        for pos, final_name in enumerate(self._presenter.state.final_columns):
            row_f = ctk.CTkFrame(self._grid_container, fg_color="transparent")
            row_f.pack(fill="x", pady=2)

            btn_del = ctk.CTkButton(
                row_f,
                text="✕",
                width=26,
                height=26,
                fg_color=PALETTE["error_bg"],
                text_color=PALETTE["error_fg"],
                hover_color="#FECACA",
                command=lambda p=pos: self._remove_position(p),
            )
            btn_del.pack(side="left", padx=(2, 1))
            Tooltip(btn_del, "Remover esta posicao (coluna final)")

            btn_up = ctk.CTkButton(
                row_f,
                text="↑",
                width=24,
                height=26,
                fg_color=PALETTE["neutral_bg"],
                text_color=PALETTE["text"],
                hover_color="#CBD5E1",
                state="normal" if pos > 0 else "disabled",
                command=lambda p=pos: self._move_position(p, -1),
            )
            btn_up.pack(side="left", padx=1)
            Tooltip(btn_up, "Mover coluna acima")

            btn_dn = ctk.CTkButton(
                row_f,
                text="↓",
                width=24,
                height=26,
                fg_color=PALETTE["neutral_bg"],
                text_color=PALETTE["text"],
                hover_color="#CBD5E1",
                state="normal" if pos < total_pos - 1 else "disabled",
                command=lambda p=pos: self._move_position(p, 1),
            )
            btn_dn.pack(side="left", padx=(1, 3))
            Tooltip(btn_dn, "Mover coluna abaixo")

            ctk.CTkLabel(row_f, text=f"#{pos + 1}", font=FONTS["body_bold"], width=44).pack(
                side="left", padx=2
            )
            name_var = ctk.StringVar(value=final_name)
            name_var.trace_add(
                "write",
                lambda *_a, p=pos, v=name_var: self._on_final_name_change(p, v.get()),
            )
            ctk.CTkComboBox(row_f, variable=name_var, values=existing_headers, width=165).pack(
                side="left", padx=4
            )

            for tbl in visible_tables:
                key = tbl.label or tbl.path.name
                bindings = self._presenter.state.file_bindings.get(key, [])
                cur = bindings[pos] if pos < len(bindings) else None
                col_var = ctk.StringVar(value=cur if cur else self.BLANK_LABEL)
                cb = ctk.CTkComboBox(
                    row_f,
                    variable=col_var,
                    values=[self.BLANK_LABEL, *tbl.headers],
                    width=130,
                    state="readonly",
                    command=lambda val, fn=key, p=pos: self._on_binding_change(fn, p, val),
                )
                cb.pack(side="left", padx=4)

    def _on_final_name_change(self, pos: int, value: str) -> None:
        self._presenter.set_final_column_name(pos, value)
        self._val_col_combo.configure(values=list(self._presenter.state.final_columns))
        self._refresh_run_button()

    def _on_binding_change(self, filename: str, pos: int, value: str) -> None:
        self._presenter.set_file_binding(filename, pos, None if value == self.BLANK_LABEL else value)
        self._refresh_preview()

    def _refresh_preview(self) -> None:
        try:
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
        if self._run_btn is not None:
            err = self._presenter.validate_before_run(self._out_var.get())
            self._run_btn.configure(state="normal" if err is None else "disabled")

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

        def _work(on_progress: Any, cancel_event: Any) -> Any:
            return self._presenter.execute(
                output_dir=out_dir,
                output_format=fmt,
                include_origin=include_origin,
                validation_preset=preset_key,
                validation_column=val_col,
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
                f"Concluido! {len(result.valid_df)} valida(s), {len(result.invalid_df)} com inconformidade.",
                ok=True,
            )

    def _on_error(self, err: FriendlyError) -> None:
        self._refresh_run_button()
        if self._progress is not None:
            self._progress.finish("Falha na unificacao.", ok=False)
        self.show_error(err, on_retry=self._execute)
