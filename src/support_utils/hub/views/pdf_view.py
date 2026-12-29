"""Tela minimalista para conversão de PDFs em planilhas CSV/Excel com modo de leitura."""

from __future__ import annotations

from collections.abc import Callable
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from support_utils.hub.components import Tooltip
from support_utils.hub.presenters import FriendlyError, PdfPresenter
from support_utils.hub.presenters.workers import run_pdf_conversion_worker
from support_utils.hub.theme import FONTS, PALETTE
from support_utils.hub.views.base_view import BaseModuleView
from support_utils.pdf_converter import ExtractionStrategy

_STRATEGY_LABELS: dict[str, ExtractionStrategy] = {
    "Automático (recomendado)": "default",
    "Tabela com linhas/bordas (ex.: SIGAA)": "lattice",
    "Tabela sem bordas (por alinhamento de texto)": "stream",
}


class PdfView(BaseModuleView):
    """Converte um PDF único ou uma pasta inteira com progresso, avisos parciais e recuperação."""

    def __init__(
        self,
        master: Any,
        on_running_change: Callable[[bool], None] | None = None,
    ) -> None:
        super().__init__(master, on_running_change=on_running_change)
        self._presenter = PdfPresenter()

        self.build_header(
            title="PDF para Planilha",
            subtitle="Extraia tabelas de um arquivo PDF ou de uma pasta inteira para CSV e/ou Excel.",
            help_title="PDF para Planilha",
            help_text=(
                "1. Escolha um arquivo PDF ou uma pasta com vários PDFs.\n"
                "2. Escolha se quer receber em CSV (com acentos prontos para Excel), Excel (.xlsx) ou ambos.\n"
                "3. Se o PDF não tiver linhas/bordas desenhadas na tabela, mude 'Modo de leitura' para "
                "'Tabela sem bordas (por alinhamento de texto)'.\n"
                "4. Clique em 'Converter agora'. O arquivo original nunca é modificado.\n\n"
                "Observação: PDFs digitalizados como imagem (sem texto selecionável) requerem OCR antes."
            ),
        )

        card = self.create_card()
        ctk.CTkLabel(
            card,
            text="1. Arquivo PDF ou pasta com PDFs",
            font=FONTS["body_bold"],
            text_color=PALETTE["text"],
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
            card, text="2. Formato de saída", font=FONTS["body_bold"], text_color=PALETTE["text"]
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
            "3. Pasta de saída (opcional — deixe em branco para criar ao lado do PDF)",
            self._out_var,
            placeholder="Opcional...",
        )

        strat_row = ctk.CTkFrame(card, fg_color="transparent")
        strat_row.pack(fill="x", padx=16, pady=(12, 4))
        ctk.CTkLabel(
            strat_row,
            text="Modo de leitura das tabelas:",
            font=FONTS["body_bold"],
            text_color=PALETTE["text"],
        ).pack(side="left", padx=(0, 10))
        self._strategy_var = ctk.StringVar(value="Automático (recomendado)")
        strat_cb = ctk.CTkComboBox(
            strat_row,
            variable=self._strategy_var,
            values=list(_STRATEGY_LABELS.keys()),
            width=310,
            state="readonly",
        )
        strat_cb.pack(side="left")
        Tooltip(
            strat_cb,
            "Use 'Tabela sem bordas' se a extração automática vier vazia em PDFs sem grade desenhada.",
        )

        self._dedup_var = ctk.BooleanVar(value=True)
        chk = ctk.CTkCheckBox(
            card, text="Remover cabeçalhos repetidos entre páginas", variable=self._dedup_var
        )
        chk.pack(anchor="w", padx=16, pady=(10, 14))
        Tooltip(chk, "Quando uma tabela ocupa várias páginas, evita repetir a linha de título.")

        self._warn_banner = ctk.CTkLabel(
            card,
            text="",
            font=FONTS["small"],
            text_color=PALETTE["warning_fg"],
            anchor="w",
            justify="left",
            wraplength=700,
        )

        self.build_action_bar(
            run_text="Converter agora",
            on_run=self._execute,
            run_width=170,
            open_width=170,
            initial_hint="Escolha um arquivo PDF ou uma pasta com PDFs para continuar.",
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
        err = self._presenter.validate_inputs(self._input_var.get())
        self.set_action_ready(err is None, err or "")

    def _set_warning_banner(self, message: str) -> None:
        if message:
            self._warn_banner.configure(text=message)
            self._warn_banner.pack(fill="x", padx=16, pady=(0, 12))
        else:
            self._warn_banner.pack_forget()

    def _execute(self) -> None:
        self.clear_error()
        self._set_warning_banner("")
        if self._run_btn is not None:
            self._run_btn.configure(state="disabled")
        if self._open_btn is not None:
            self._open_btn.configure(state="disabled")

        strategy = _STRATEGY_LABELS.get(self._strategy_var.get(), "default")
        self.run_background_task(
            start_message="Iniciando conversão do PDF em processo isolado...",
            process_worker=run_pdf_conversion_worker,
            process_kwargs={
                "input_path": self._input_var.get(),
                "output_dir": self._out_var.get(),
                "output_format": self._format_var.get(),
                "strategy": strategy,
                "deduplicate_headers": self._dedup_var.get(),
            },
            on_done=self._on_done,
            on_error=self._on_error,
            on_cancelled=self._on_cancelled,
        )

    def _on_cancelled(self, message: str) -> None:
        self._refresh_state()
        if self._progress is not None:
            self._progress.finish(message, ok=False, cancelled=True)

    def _on_done(self, batch: Any) -> None:
        self._refresh_state()
        if batch.failed > 0 and batch.succeeded == 0:
            first_err = next((f.error for f in batch.files if f.error), "Erro ao converter.")
            if self._progress is not None:
                self._progress.finish("Falha na conversão.", ok=False)
            self.show_error(
                FriendlyError(
                    what_happened=first_err,
                    how_to_fix="Confira se o PDF não está protegido por senha ou corrompido.",
                ),
                on_retry=self._execute,
            )
            return

        first_ok = next((f for f in batch.files if f.success and f.output_files), None)
        if first_ok is not None:
            self._last_output = str(first_ok.output_files[0].parent)
            if self._open_btn is not None:
                self._open_btn.configure(state="normal")

        if batch.failed > 0:
            failed_names = ", ".join(f.pdf_path.name for f in batch.files if not f.success)
            self._set_warning_banner(
                f"Atenção: {batch.failed} arquivo(s) falharam ({failed_names}). "
                "Os demais foram convertidos normalmente."
            )
            if self._progress is not None:
                self._progress.finish(
                    f"Concluído com avisos: {batch.succeeded} convertido(s), {batch.failed} falha(s).",
                    ok=True,
                )
        elif batch.total_rows == 0:
            self._set_warning_banner(
                "Nenhuma linha de tabela foi encontrada. Se o PDF tiver texto selecionável, "
                "tente mudar 'Modo de leitura' para 'Tabela sem bordas'. PDFs escaneados requerem OCR."
            )
            if self._progress is not None:
                self._progress.finish("Concluído, mas 0 linhas foram extraídas.", ok=True)
        elif self._progress is not None:
            self._progress.finish(
                f"Concluído! {batch.succeeded} arquivo(s) convertido(s), {batch.total_rows} linha(s) extraída(s).",
                ok=True,
            )

    def _on_error(self, err: FriendlyError) -> None:
        self._refresh_state()
        if self._progress is not None:
            self._progress.finish("Não foi possível concluir.", ok=False)
        self.show_error(err, on_retry=self._execute)
