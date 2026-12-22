"""Tela minimalista para conversao de PDFs em planilhas CSV/Excel."""

from __future__ import annotations

from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from support_utils.core.os_utils import open_path_cross_platform
from support_utils.hub.components import ErrorCard, HelpDialog, ProgressPanel, Tooltip
from support_utils.hub.presenters import FriendlyError, PdfPresenter, TaskRunner
from support_utils.hub.theme import FONTS, PALETTE, SPACING


class PdfView(ctk.CTkScrollableFrame):
    """Converte um PDF unico ou uma pasta inteira com progresso e recuperacao de erro."""

    def __init__(self, master: Any) -> None:
        super().__init__(master, fg_color=PALETTE["bg"])
        self._presenter = PdfPresenter()
        self._runner = TaskRunner()
        self._error_widget: ErrorCard | None = None
        self._last_output_dir = ""

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=SPACING["page_pad"], pady=(SPACING["page_pad"], 4))
        ctk.CTkLabel(
            header,
            text="PDF para Planilha",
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
            text="Extraia tabelas de um arquivo PDF ou de uma pasta inteira para CSV e/ou Excel.",
            font=FONTS["subtitle"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=SPACING["page_pad"], pady=(0, 14))

        card = ctk.CTkFrame(
            self,
            fg_color=PALETTE["surface"],
            border_color=PALETTE["border"],
            border_width=1,
            corner_radius=12,
        )
        card.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 12))

        ctk.CTkLabel(
            card, text="1. Arquivo PDF ou pasta com PDFs", font=FONTS["body_bold"], text_color=PALETTE["text"]
        ).pack(anchor="w", padx=16, pady=(14, 4))
        in_row = ctk.CTkFrame(card, fg_color="transparent")
        in_row.pack(fill="x", padx=16, pady=(0, 10))
        self._input_var = ctk.StringVar()
        self._input_var.trace_add("write", lambda *_: self._refresh_state())
        ctk.CTkEntry(
            in_row, textvariable=self._input_var, placeholder_text="Selecione um PDF ou pasta..."
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(in_row, text="Escolher PDF", width=115, command=self._pick_pdf).pack(
            side="left", padx=(0, 6)
        )
        ctk.CTkButton(
            in_row,
            text="Escolher pasta",
            width=115,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=self._pick_input_dir,
        ).pack(side="left")

        ctk.CTkLabel(
            card, text="2. Formato de saida", font=FONTS["body_bold"], text_color=PALETTE["text"]
        ).pack(anchor="w", padx=16, pady=(6, 4))
        self._format_var = ctk.StringVar(value="ambos")
        fmt_row = ctk.CTkFrame(card, fg_color="transparent")
        fmt_row.pack(anchor="w", padx=16, pady=(0, 10))
        for val, lbl in [("csv", "CSV (Excel PT-BR)"), ("xlsx", "Excel (.xlsx)"), ("ambos", "Ambos")]:
            ctk.CTkRadioButton(fmt_row, text=lbl, variable=self._format_var, value=val).pack(
                side="left", padx=(0, 16)
            )

        ctk.CTkLabel(
            card,
            text="3. Pasta de saida (opcional — deixe em branco para criar ao lado do PDF)",
            font=FONTS["body_bold"],
            text_color=PALETTE["text"],
        ).pack(anchor="w", padx=16, pady=(6, 4))
        out_row = ctk.CTkFrame(card, fg_color="transparent")
        out_row.pack(fill="x", padx=16, pady=(0, 12))
        self._out_var = ctk.StringVar()
        ctk.CTkEntry(out_row, textvariable=self._out_var, placeholder_text="Opcional...").pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        ctk.CTkButton(
            out_row,
            text="Escolher pasta",
            width=115,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=self._pick_out_dir,
        ).pack(side="left")

        self._dedup_var = ctk.BooleanVar(value=True)
        chk = ctk.CTkCheckBox(
            card, text="Remover cabecalhos repetidos entre paginas", variable=self._dedup_var
        )
        chk.pack(anchor="w", padx=16, pady=(0, 14))
        Tooltip(chk, "Quando uma tabela ocupa varias paginas, evita repetir a linha de titulo.")

        action_row = ctk.CTkFrame(self, fg_color="transparent")
        action_row.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 12))
        self._run_btn = ctk.CTkButton(
            action_row,
            text="Converter agora",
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

    def _pick_pdf(self) -> None:
        chosen = filedialog.askopenfilename(title="Escolha um arquivo PDF", filetypes=[("PDF", "*.pdf")])
        if chosen:
            self._input_var.set(chosen)

    def _pick_input_dir(self) -> None:
        chosen = filedialog.askdirectory(title="Escolha uma pasta com PDFs")
        if chosen:
            self._input_var.set(chosen)

    def _pick_out_dir(self) -> None:
        chosen = filedialog.askdirectory(title="Escolha a pasta de saida")
        if chosen:
            self._out_var.set(chosen)

    def _refresh_state(self) -> None:
        valid = self._presenter.validate_inputs(self._input_var.get()) is None
        self._run_btn.configure(state="normal" if valid else "disabled")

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
        self._progress.start("Iniciando conversao do PDF...")

        in_path = self._input_var.get()
        out_dir = self._out_var.get()
        fmt = self._format_var.get()
        dedup = self._dedup_var.get()

        def _work(cancel_event: Any) -> Any:
            return self._presenter.convert(
                input_path=in_path,
                output_dir=out_dir,
                output_format=fmt,
                deduplicate_headers=dedup,
                on_progress=lambda s, t, m: self.after(0, self._progress.update_progress, s, t, m),
                cancel_event=cancel_event,
            )

        def _done(batch: Any) -> None:
            self.after(0, self._on_done, batch)

        def _err(ferr: FriendlyError) -> None:
            self.after(0, self._on_error, ferr)

        self._runner.run_async(_work, _done, _err)

    def _on_done(self, batch: Any) -> None:
        self._refresh_state()
        if batch.failed > 0 and batch.succeeded == 0:
            first_err = next((f.error for f in batch.files if f.error), "Erro ao converter.")
            self._progress.finish("Falha na conversao.", ok=False)
            self._show_error(
                FriendlyError(
                    what_happened=first_err,
                    how_to_fix="Confira se o PDF nao esta protegido por senha ou corrompido.",
                )
            )
            return
        first_ok = next((f for f in batch.files if f.success and f.output_files), None)
        if first_ok is not None:
            self._last_output_dir = str(first_ok.output_files[0].parent)
            self._open_btn.configure(state="normal")
        self._progress.finish(
            f"Concluido! {batch.succeeded} arquivo(s) convertido(s), {batch.total_rows} linha(s) extraida(s).",
            ok=True,
        )

    def _on_error(self, err: FriendlyError) -> None:
        self._refresh_state()
        self._progress.finish("Nao foi possivel concluir.", ok=False)
        self._show_error(err)

    def _open_output(self) -> None:
        if self._last_output_dir:
            from pathlib import Path

            open_path_cross_platform(Path(self._last_output_dir))

    def _show_help(self) -> None:
        HelpDialog(
            self,
            "PDF para Planilha",
            "1. Escolha um arquivo PDF ou uma pasta com varios PDFs.\n"
            "2. Escolha se quer receber em CSV (com acentos prontos para Excel), Excel (.xlsx) ou ambos.\n"
            "3. Clique em 'Converter agora'.\n\n"
            "O arquivo original nunca e modificado.",
        )
