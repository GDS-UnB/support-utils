"""Tela minimalista para UNION vertical posicional (estilo PowerBI)."""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from support_utils.core.os_utils import open_path_cross_platform
from support_utils.hub.components import ErrorCard, HelpDialog, PreviewTable, ProgressPanel
from support_utils.hub.presenters import FriendlyError, TaskRunner, UnionPresenter
from support_utils.hub.theme import FONTS, PALETTE, SPACING


class UnionView(ctk.CTkScrollableFrame):
    """Permite escolher multiplas tabelas, alinhar colunas por ordem e definir nomes finais."""

    BLANK_LABEL = "[Em branco]"

    def __init__(self, master: Any) -> None:
        super().__init__(master, fg_color=PALETTE["bg"])
        self._presenter = UnionPresenter()
        self._runner = TaskRunner()
        self._error_widget: ErrorCard | None = None
        self._last_output_dir = ""
        self._preset_labels = self._presenter.available_presets()
        self._label_to_preset = {lbl: key for key, lbl in self._preset_labels.items()}

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=SPACING["page_pad"], pady=(SPACING["page_pad"], 4))
        ctk.CTkLabel(
            header,
            text="Juntar Planilhas (UNION estilo PowerBI)",
            font=FONTS["title"],
            text_color=PALETTE["text"],
        ).pack(side="left")
        ctk.CTkButton(
            header,
            text="? Ajuda",
            width=84,
            command=self._show_help,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
        ).pack(side="right")

        ctk.CTkLabel(
            self,
            text="Empilhe varias tabelas (1a coluna com 1a, 2a com 2a) e escolha o nome final de cada coluna.",
            font=FONTS["subtitle"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=SPACING["page_pad"], pady=(0, 14))

        # Passo 1: Selecao de arquivos
        step1 = self._card()
        ctk.CTkLabel(
            step1, text="Passo 1 — Selecione as planilhas (.csv / .xlsx)", font=FONTS["body_bold"]
        ).pack(anchor="w", padx=16, pady=(12, 6))
        s1_btns = ctk.CTkFrame(step1, fg_color="transparent")
        s1_btns.pack(fill="x", padx=16, pady=(0, 8))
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
        step2 = self._card()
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
        ).pack(side="right")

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
        step3 = self._card()
        ctk.CTkLabel(step3, text="Passo 3 — Saida e conferencias opcionais", font=FONTS["body_bold"]).pack(
            anchor="w", padx=16, pady=(12, 6)
        )
        out_row = ctk.CTkFrame(step3, fg_color="transparent")
        out_row.pack(fill="x", padx=16, pady=(0, 8))
        self._out_var = ctk.StringVar()
        self._out_var.trace_add("write", lambda *_: self._refresh_run_button())
        ctk.CTkEntry(
            out_row, textvariable=self._out_var, placeholder_text="Pasta onde salvar o arquivo..."
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            out_row,
            text="Escolher pasta",
            width=120,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=self._pick_out_dir,
        ).pack(side="left")

        opt_row = ctk.CTkFrame(step3, fg_color="transparent")
        opt_row.pack(fill="x", padx=16, pady=(0, 12))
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

        action_row = ctk.CTkFrame(self, fg_color="transparent")
        action_row.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 10))
        self._run_btn = ctk.CTkButton(
            action_row,
            text="Unificar planilhas",
            command=self._execute,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            state="disabled",
            width=170,
        )
        self._run_btn.pack(side="right")
        self._open_btn = ctk.CTkButton(
            action_row,
            text="Abrir pasta de saida",
            command=self._open_output,
            fg_color=PALETTE["success_fg"],
            hover_color="#14532D",
            state="disabled",
            width=170,
        )
        self._open_btn.pack(side="right", padx=(0, 10))

        self._error_slot = ctk.CTkFrame(self, fg_color="transparent")
        self._error_slot.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 8))

        self._progress = ProgressPanel(self, on_cancel=self._runner.cancel)
        self._progress.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 20))

    def _card(self) -> ctk.CTkFrame:
        f = ctk.CTkFrame(
            self,
            fg_color=PALETTE["surface"],
            border_color=PALETTE["border"],
            border_width=1,
            corner_radius=12,
        )
        f.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 12))
        return f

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

    def _pick_out_dir(self) -> None:
        chosen = filedialog.askdirectory(title="Escolha a pasta de saida")
        if chosen:
            self._out_var.set(chosen)

    def _load_paths(self, paths: list[Path]) -> None:
        self._clear_error()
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

    def _rebuild_grid(self) -> None:
        for child in self._grid_container.winfo_children():
            child.destroy()

        ok_tables = [t for t in self._presenter.state.tables if not t.error]
        if not ok_tables:
            ctk.CTkLabel(
                self._grid_container,
                text="Nenhum arquivo valido carregado.",
                text_color=PALETTE["text_muted"],
            ).pack(anchor="w", pady=6)
            return

        existing_headers = self._presenter.all_existing_headers()
        self._val_col_combo.configure(values=list(self._presenter.state.final_columns))
        if self._presenter.state.final_columns and not self._val_col_var.get():
            self._val_col_var.set(self._presenter.state.final_columns[0])

        # Cabecalho da grade
        hdr = ctk.CTkFrame(self._grid_container, fg_color=PALETTE["bg"], corner_radius=6)
        hdr.pack(fill="x", pady=(0, 4))
        ctk.CTkLabel(hdr, text="Ordem", font=FONTS["small"], width=55).pack(side="left", padx=4)
        ctk.CTkLabel(hdr, text="Nome final (escolha ou digite)", font=FONTS["small"], width=190).pack(
            side="left", padx=4
        )
        for tbl in ok_tables[:4]:
            ctk.CTkLabel(hdr, text=tbl.path.name[:20], font=FONTS["small"], width=145).pack(
                side="left", padx=4
            )
        if len(ok_tables) > 4:
            ctk.CTkLabel(hdr, text=f"+{len(ok_tables) - 4} arq.", font=FONTS["small"]).pack(
                side="left", padx=4
            )

        for pos, final_name in enumerate(self._presenter.state.final_columns):
            row_f = ctk.CTkFrame(self._grid_container, fg_color="transparent")
            row_f.pack(fill="x", pady=2)

            ctk.CTkLabel(row_f, text=f"#{pos + 1}", font=FONTS["body_bold"], width=55).pack(
                side="left", padx=4
            )
            name_var = ctk.StringVar(value=final_name)
            name_var.trace_add(
                "write",
                lambda *_a, p=pos, v=name_var: self._on_final_name_change(p, v.get()),
            )
            ctk.CTkComboBox(row_f, variable=name_var, values=existing_headers, width=190).pack(
                side="left", padx=4
            )

            for tbl in ok_tables[:4]:
                cur = self._presenter.state.file_bindings.get(tbl.path.name, [])[pos]
                col_var = ctk.StringVar(value=cur if cur else self.BLANK_LABEL)
                cb = ctk.CTkComboBox(
                    row_f,
                    variable=col_var,
                    values=[self.BLANK_LABEL, *tbl.headers],
                    width=145,
                    state="readonly",
                    command=lambda val, fn=tbl.path.name, p=pos: self._on_binding_change(fn, p, val),
                )
                cb.pack(side="left", padx=4)

            ctk.CTkButton(
                row_f,
                text="✕",
                width=30,
                fg_color=PALETTE["error_bg"],
                text_color=PALETTE["error_fg"],
                hover_color="#FECACA",
                command=lambda p=pos: self._remove_position(p),
            ).pack(side="right", padx=4)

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
            self._clear_error()
        except Exception as exc:
            self._show_error(
                FriendlyError(
                    what_happened=str(exc),
                    how_to_fix="Ajuste os nomes finais das colunas no Passo 2 para continuar.",
                )
            )

    def _refresh_run_button(self) -> None:
        err = self._presenter.validate_before_run(self._out_var.get())
        self._run_btn.configure(state="normal" if err is None else "disabled")

    def _clear_error(self) -> None:
        if self._error_widget is not None:
            self._error_widget.destroy()
            self._error_widget = None

    def _show_error(self, err: FriendlyError) -> None:
        self._clear_error()
        self._error_widget = ErrorCard(
            self._error_slot, err, on_retry=self._execute, on_dismiss=self._clear_error
        )
        self._error_widget.pack(fill="x")

    def _execute(self) -> None:
        self._clear_error()
        self._run_btn.configure(state="disabled")
        self._open_btn.configure(state="disabled")
        self._progress.start("Unificando planilhas...")

        out_dir = self._out_var.get()
        fmt = self._format_var.get()
        include_origin = self._origin_var.get()
        preset_key = self._label_to_preset.get(self._preset_var.get(), "")
        val_col = self._val_col_var.get()

        def _work(cancel_event: Any) -> Any:
            return self._presenter.execute(
                output_dir=out_dir,
                output_format=fmt,
                include_origin=include_origin,
                validation_preset=preset_key,
                validation_column=val_col,
                on_progress=lambda s, t, m: self.after(0, self._progress.update_progress, s, t, m),
                cancel_event=cancel_event,
            )

        self._runner.run_async(
            _work,
            lambda payload: self.after(0, self._on_done, payload),
            lambda ferr: self.after(0, self._on_error, ferr),
        )

    def _on_done(self, payload: Any) -> None:
        result, written = payload
        self._refresh_run_button()
        if written:
            self._last_output_dir = str(written[0].parent)
            self._open_btn.configure(state="normal")
        self._progress.finish(
            f"Concluido! {len(result.valid_df)} valida(s), {len(result.invalid_df)} com inconformidade.",
            ok=True,
        )

    def _on_error(self, err: FriendlyError) -> None:
        self._refresh_run_button()
        self._progress.finish("Falha na unificacao.", ok=False)
        self._show_error(err)

    def _open_output(self) -> None:
        if self._last_output_dir:
            open_path_cross_platform(Path(self._last_output_dir))

    def _show_help(self) -> None:
        HelpDialog(
            self,
            "Juntar Planilhas (UNION estilo PowerBI)",
            "1. Escolha todos os arquivos CSV ou XLSX que serao empilhados.\n"
            "2. Na grade, cada linha (#1, #2...) representa uma coluna final do arquivo unido.\n"
            "   • A unificacao ocorre pela ordem: 1a coluna com 1a, 2a com 2a.\n"
            "   • Em 'Nome final', escolha um dos nomes existentes ou digite um nome novo.\n"
            "   • Se algum arquivo nao tiver determinada coluna, selecione '[Em branco]'.\n"
            "3. Clique em 'Unificar planilhas'. O arquivo sera salvo sem alterar os originais.",
        )
