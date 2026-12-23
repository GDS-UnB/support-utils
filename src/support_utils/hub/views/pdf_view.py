"""Tela minimalista para conversao de PDFs em planilhas CSV/Excel."""

from __future__ import annotations

from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from support_utils.hub.components import Tooltip
from support_utils.hub.presenters import FriendlyError, PdfPresenter
from support_utils.hub.theme import FONTS, PALETTE
from support_utils.hub.views.base_view import BaseModuleView


class PdfView(BaseModuleView):
    """Converte um PDF unico ou uma pasta inteira com progresso e recuperacao de erro."""

    def __init__(self, master: Any) -> None:
        super().__init__(master)
        self._presenter = PdfPresenter()

        self.build_header(
            title="PDF para Planilha",
            subtitle="Extraia tabelas de um arquivo PDF ou de uma pasta inteira para CSV e/ou Excel.",
            help_title="PDF para Planilha",
            help_text=(
                "1. Escolha um arquivo PDF ou uma pasta com varios PDFs.\n"
                "2. Escolha se quer receber em CSV (com acentos prontos para Excel), Excel (.xlsx) ou ambos.\n"
                "3. Clique em 'Converter agora'.\n\n"
                "O arquivo original nunca e modificado."
            ),
        )

        card = self.create_card()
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

        self._out_var = ctk.StringVar()
        self.add_dir_picker_row(
            card,
            "3. Pasta de saida (opcional — deixe em branco para criar ao lado do PDF)",
            self._out_var,
            placeholder="Opcional...",
        )

        self._dedup_var = ctk.BooleanVar(value=True)
        chk = ctk.CTkCheckBox(
            card, text="Remover cabecalhos repetidos entre paginas", variable=self._dedup_var
        )
        chk.pack(anchor="w", padx=16, pady=(12, 14))
        Tooltip(chk, "Quando uma tabela ocupa varias paginas, evita repetir a linha de titulo.")

        self.build_action_bar(
            run_text="Converter agora",
            on_run=self._execute,
            run_width=170,
            open_width=170,
        )

    def _pick_pdf(self) -> None:
        chosen = filedialog.askopenfilename(title="Escolha um arquivo PDF", filetypes=[("PDF", "*.pdf")])
        if chosen:
            self._input_var.set(chosen)

    def _pick_input_dir(self) -> None:
        chosen = filedialog.askdirectory(title="Escolha uma pasta com PDFs")
        if chosen:
            self._input_var.set(chosen)

    def _refresh_state(self) -> None:
        if self._run_btn is not None:
            valid = self._presenter.validate_inputs(self._input_var.get()) is None
            self._run_btn.configure(state="normal" if valid else "disabled")

    def _execute(self) -> None:
        self.clear_error()
        if self._run_btn is not None:
            self._run_btn.configure(state="disabled")
        if self._open_btn is not None:
            self._open_btn.configure(state="disabled")
        if self._progress is not None:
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
                on_progress=lambda s, t, m: (
                    self.after(0, self._progress.update_progress, s, t, m)
                    if self._progress is not None
                    else None
                ),
                cancel_event=cancel_event,
            )

        self._runner.run_async(
            _work,
            lambda batch: self.after(0, self._on_done, batch),
            lambda ferr: self.after(0, self._on_error, ferr),
        )

    def _on_done(self, batch: Any) -> None:
        self._refresh_state()
        if batch.failed > 0 and batch.succeeded == 0:
            first_err = next((f.error for f in batch.files if f.error), "Erro ao converter.")
            if self._progress is not None:
                self._progress.finish("Falha na conversao.", ok=False)
            self.show_error(
                FriendlyError(
                    what_happened=first_err,
                    how_to_fix="Confira se o PDF nao esta protegido por senha ou corrompido.",
                ),
                on_retry=self._execute,
            )
            return
        first_ok = next((f for f in batch.files if f.success and f.output_files), None)
        if first_ok is not None:
            self._last_output = str(first_ok.output_files[0].parent)
            if self._open_btn is not None:
                self._open_btn.configure(state="normal")
        if self._progress is not None:
            self._progress.finish(
                f"Concluido! {batch.succeeded} arquivo(s) convertido(s), {batch.total_rows} linha(s) extraida(s).",
                ok=True,
            )

    def _on_error(self, err: FriendlyError) -> None:
        self._refresh_state()
        if self._progress is not None:
            self._progress.finish("Nao foi possivel concluir.", ok=False)
        self.show_error(err, on_retry=self._execute)
