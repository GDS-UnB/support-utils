"""Secao independente da Disciplina GDS (UnB): escala 0-100, mencoes UnB e arredondamento."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk
import pandas as pd

from support_utils.core.os_utils import open_path_cross_platform
from support_utils.hub.components import ErrorCard, HelpDialog, PreviewTable
from support_utils.hub.presenters import FriendlyError, GdsPresenter, translate_exception
from support_utils.hub.theme import FONTS, PALETTE, SPACING
from support_utils.workflows.disciplina_gds import ClosingOptions, parse_decimal


class GdsView(ctk.CTkScrollableFrame):
    """Ferramenta autonoma para fechamento de notas GDS/UnB com alerta preventivo >10 e previa."""

    def __init__(self, master: Any) -> None:
        super().__init__(master, fg_color=PALETTE["bg"])
        self._presenter = GdsPresenter()
        self._error_widget: ErrorCard | None = None
        self._last_output = ""
        self._excluded: set[int] = set()
        self._last_options: ClosingOptions | None = None

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=SPACING["page_pad"], pady=(SPACING["page_pad"], 4))
        ctk.CTkLabel(
            header,
            text="Disciplina GDS — Notas, Mencoes UnB e Arredondamento",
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
            text="Funciona sozinho em qualquer planilha de notas. Aplica mencoes UnB e arredonda apenas quando mudar de mencao (freq >= 75%).",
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

        self._file_var = ctk.StringVar()
        ctk.CTkLabel(card, text="1. Planilha de notas (.csv / .xlsx)", font=FONTS["body_bold"]).pack(
            anchor="w", padx=16, pady=(12, 4)
        )
        frow = ctk.CTkFrame(card, fg_color="transparent")
        frow.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkEntry(frow, textvariable=self._file_var).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(frow, text="Escolher", width=100, command=self._pick_file).pack(side="left")

        self._scale_alert = ctk.CTkLabel(
            card,
            text="",
            font=FONTS["small"],
            text_color=PALETTE["warning_fg"],
            anchor="w",
        )
        self._scale_alert.pack(fill="x", padx=16, pady=(0, 6))

        opts1 = ctk.CTkFrame(card, fg_color="transparent")
        opts1.pack(fill="x", padx=16, pady=(0, 8))
        self._grade_col_var = ctk.StringVar(value="NotaFinal")
        self._freq_col_var = ctk.StringVar(value="Frequencia (%)")
        self._mention_col_var = ctk.StringVar(value="Mencao")
        ctk.CTkLabel(opts1, text="Coluna nota:", font=FONTS["small"]).pack(side="left", padx=(0, 4))
        self._grade_cb = ctk.CTkComboBox(opts1, variable=self._grade_col_var, values=["NotaFinal"], width=130)
        self._grade_cb.pack(side="left", padx=(0, 12))
        ctk.CTkLabel(opts1, text="Frequencia:", font=FONTS["small"]).pack(side="left", padx=(0, 4))
        self._freq_cb = ctk.CTkComboBox(
            opts1, variable=self._freq_col_var, values=["Frequencia (%)"], width=135
        )
        self._freq_cb.pack(side="left", padx=(0, 12))
        ctk.CTkLabel(opts1, text="Mencao:", font=FONTS["small"]).pack(side="left", padx=(0, 4))
        self._mention_cb = ctk.CTkComboBox(
            opts1, variable=self._mention_col_var, values=["Mencao"], width=110
        )
        self._mention_cb.pack(side="left")

        opts2 = ctk.CTkFrame(card, fg_color="transparent")
        opts2.pack(fill="x", padx=16, pady=(0, 14))
        self._scale_var = ctk.StringVar(value="manter_0_10")
        ctk.CTkLabel(opts2, text="Escala:", font=FONTS["small"]).pack(side="left", padx=(0, 4))
        ctk.CTkComboBox(
            opts2,
            variable=self._scale_var,
            values=["manter_0_10", "converter_0_100_para_0_10", "manter_0_100"],
            width=210,
            state="readonly",
        ).pack(side="left", padx=(0, 16))
        self._tol_var = ctk.StringVar(value="0.1")
        ctk.CTkLabel(opts2, text="Arredondar ate (decimos):", font=FONTS["small"]).pack(
            side="left", padx=(0, 4)
        )
        ctk.CTkEntry(opts2, textvariable=self._tol_var, width=60).pack(side="left", padx=(0, 16))
        self._min_freq_var = ctk.StringVar(value="75.0")
        ctk.CTkLabel(opts2, text="Freq. min (%):", font=FONTS["small"]).pack(side="left", padx=(0, 4))
        ctk.CTkEntry(opts2, textvariable=self._min_freq_var, width=60).pack(side="left")

        prev_btn_row = ctk.CTkFrame(self, fg_color="transparent")
        prev_btn_row.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 6))
        ctk.CTkButton(
            prev_btn_row,
            text="Gerar previa de arredondamentos",
            command=self._run_preview,
            fg_color=PALETTE["accent"],
            hover_color="#1D4ED8",
            width=220,
        ).pack(side="left")
        self._summary_lbl = ctk.CTkLabel(
            prev_btn_row, text="", font=FONTS["body_bold"], text_color=PALETTE["primary"]
        )
        self._summary_lbl.pack(side="left", padx=12)

        self._preview_table = PreviewTable(self, height=7)
        self._preview_table.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 12))

        self._error_slot = ctk.CTkFrame(self, fg_color="transparent")
        self._error_slot.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 8))

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 20))
        ctk.CTkButton(
            footer,
            text="Gerar Planilha Final de Fechamento",
            command=self._export,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            width=240,
        ).pack(side="right")
        self._open_btn = ctk.CTkButton(
            footer,
            text="Abrir planilha final",
            command=lambda: open_path_cross_platform(Path(self._last_output)) if self._last_output else None,
            fg_color=PALETTE["success_fg"],
            hover_color="#14532D",
            state="disabled",
            width=165,
        )
        self._open_btn.pack(side="right", padx=(0, 10))
        self._status_lbl = ctk.CTkLabel(
            footer, text="", font=FONTS["small"], text_color=PALETTE["success_fg"]
        )
        self._status_lbl.pack(side="left")

    def _pick_file(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Selecione a planilha de notas",
            filetypes=[("Planilhas CSV/Excel", "*.csv *.xlsx *.xlsm")],
        )
        if not chosen:
            return
        try:
            self._clear_error()
            self._file_var.set(chosen)
            cols = self._presenter.load_file(Path(chosen))
            self._grade_cb.configure(values=cols)
            self._freq_cb.configure(values=cols)
            self._mention_cb.configure(values=cols)
            self._excluded.clear()
            self._run_preview()
        except Exception as exc:
            self._show_error(translate_exception(exc))

    def _run_preview(self) -> None:
        try:
            self._clear_error()
            opts = ClosingOptions(
                grade_column=self._grade_col_var.get(),
                frequency_column=self._freq_col_var.get(),
                mention_column=self._mention_col_var.get(),
                scale_mode=self._scale_var.get(),
                rounding_tolerance=parse_decimal(self._tol_var.get(), default=Decimal("0.1")),
                min_frequency=parse_decimal(self._min_freq_var.get(), default=Decimal("75.0")),
            )
            self._last_options = opts
            preview = self._presenter.preview(
                grade_column=opts.grade_column,
                frequency_column=opts.frequency_column,
                mention_column=opts.mention_column,
                scale_mode=opts.scale_mode,
                tolerance_str=self._tol_var.get(),
                min_frequency_str=self._min_freq_var.get(),
            )
            if preview.probable_0_100_detected and opts.scale_mode == "manter_0_10":
                self._scale_alert.configure(
                    text="Atencao: encontramos notas acima de 10. Se estiverem na escala 0-100, mude 'Escala' para 'converter_0_100_para_0_10'."
                )
            else:
                self._scale_alert.configure(text="")

            cand_df = pd.DataFrame(
                [
                    {
                        "MATRICULA": ev.student_id,
                        "NOME": ev.student_name,
                        "FREQ_%": str(ev.frequency),
                        "NOTA_ORIG": str(ev.original_grade),
                        "NOTA_FINAL": f"{ev.display_final_grade:.2f}",
                        "MENCAO": f"{ev.previous_mention} -> {ev.final_mention}",
                        "DELTA": f"+{ev.delta_0_10}",
                    }
                    for ev in preview.rounding_candidates
                ]
            )
            self._preview_table.load_dataframe(cand_df, max_rows=50)
            self._summary_lbl.configure(
                text=f"{len(preview.rounding_candidates)} aluno(s) elegivel(is) para mudar de mencao."
            )
        except Exception as exc:
            self._show_error(translate_exception(exc))

    def _export(self) -> None:
        try:
            self._clear_error()
            if self._presenter.file_path is None:
                raise ValueError("Selecione uma planilha de notas antes de exportar.")
            if self._last_options is None:
                self._run_preview()
            assert self._last_options is not None
            out_path = self._presenter.file_path.with_name(
                f"{self._presenter.file_path.stem}_FINAL_FECHAMENTO.xlsx"
            )
            result, saved = self._presenter.apply_and_export(
                self._last_options, out_path, excluded_row_indices=self._excluded
            )
            self._last_output = str(saved)
            self._open_btn.configure(state="normal")
            self._status_lbl.configure(
                text=f"Salvo! {result.stats['arredondamentos_aplicados']} arredondamento(s) aplicado(s)."
            )
        except Exception as exc:
            self._show_error(translate_exception(exc))

    def _clear_error(self) -> None:
        if self._error_widget is not None:
            self._error_widget.destroy()
            self._error_widget = None

    def _show_error(self, err: FriendlyError) -> None:
        self._clear_error()
        self._error_widget = ErrorCard(self._error_slot, err, on_dismiss=self._clear_error)
        self._error_widget.pack(fill="x")

    def _show_help(self) -> None:
        HelpDialog(
            self,
            "Fechamento de Notas GDS (UnB)",
            "• Escala oficial UnB: SS >= 9.0 | MS >= 7.0 | MM >= 5.0 | MI >= 3.0 | II >= 0.1 | SR = 0.0 (ou freq < 75%).\n"
            "• Arredondamento condicional: aplica ate X decimos (padrao 0.1) em todas as fronteiras de mudanca de mencao "
            "(2.9->3.0, 4.9->5.0, 6.9->7.0, 8.9->9.0), bloqueando SR por falta.\n"
            "• Se suas notas vierem de 0 a 100, selecione 'converter_0_100_para_0_10'.\n"
            "• O arquivo final sempre inclui a aba 'Auditoria_Fechamento'.",
        )
