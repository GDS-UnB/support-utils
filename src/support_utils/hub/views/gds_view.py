"""Seção independente da Disciplina GDS (UnB): escala 0–100, menções UnB e arredondamento."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk
import pandas as pd

from support_utils.hub.components import PreviewTable, Tooltip
from support_utils.hub.presenters import (
    GdsPresenter,
    count_blocked_by_frequency,
    detect_gds_columns,
    translate_exception,
)
from support_utils.hub.theme import FONTS, PALETTE, SPACING
from support_utils.hub.views.base_view import BaseModuleView
from support_utils.workflows.disciplina_gds import ClosingOptions, ClosingPreview, ScaleMode, parse_decimal

_SCALE_LABEL_TO_MODE: dict[str, ScaleMode] = {
    "Notas de 0 a 10 (manter)": "manter_0_10",
    "Converter de 0–100 para 0–10": "converter_0_100_para_0_10",
    "Manter de 0 a 100 (apenas menções)": "manter_0_100",
}
_SCALE_MODE_TO_LABEL: dict[str, str] = {v: k for k, v in _SCALE_LABEL_TO_MODE.items()}


class GdsView(BaseModuleView):
    """Ferramenta autônoma para fechamento de notas GDS/UnB com auto-detecção e ação 1-clique."""

    def __init__(
        self,
        master: Any,
        on_running_change: Callable[[bool], None] | None = None,
    ) -> None:
        super().__init__(master, on_running_change=on_running_change)
        self._presenter = GdsPresenter()
        self._excluded: set[int] = set()
        self._last_options: ClosingOptions | None = None
        self._last_preview: ClosingPreview | None = None
        self._candidate_row_indices: list[int] = []
        self._detected_id_col = "matricula"
        self._detected_name_col = "nome"

        self.build_header(
            title="Fechamento de Notas (Disciplina GDS)",
            subtitle="Aplica menções oficiais UnB e arredonda apenas quando mudar de menção (frequência ≥ 75%).",
            help_title="Fechamento de Notas GDS (UnB)",
            help_text=(
                "• Escala oficial UnB: SS ≥ 9.0 | MS ≥ 7.0 | MM ≥ 5.0 | MI ≥ 3.0 | II ≥ 0.1 | SR = 0.0 (ou freq. < 75%).\n"
                "• Arredondamento condicional: aplica até X décimos (padrão 0.1) em todas as fronteiras de mudança de menção "
                "(2.9→3.0, 4.9→5.0, 6.9→7.0, 8.9→9.0), bloqueando SR por falta.\n"
                "• As colunas de nota, frequência e menção são detectadas automaticamente ao abrir a planilha.\n"
                "• Se suas notas vierem de 0 a 100, clique no botão rápido 'Converter para 0–10 agora' ou troque a escala.\n"
                "• Dê duplo clique em qualquer aluno na prévia para incluir ou ignorar o arredondamento individualmente.\n"
                "• O arquivo final sempre inclui a aba 'Auditoria_Fechamento'."
            ),
        )

        self._build_inputs_card()
        self._build_preview_section()
        self.build_action_bar(
            run_text="Gerar Planilha Final",
            on_run=self._export,
            open_text="Abrir planilha final",
            run_width=190,
            open_width=165,
            run_initially_disabled=True,
            initial_hint="Selecione uma planilha de notas para continuar.",
            with_status_label=True,
            with_progress=False,
        )

    def _build_inputs_card(self) -> None:
        card = self.create_card()
        self._file_var = ctk.StringVar()
        self._out_var = ctk.StringVar()
        self.add_file_picker_row(
            card,
            "1. Planilha de notas (.csv / .xlsx)",
            self._file_var,
            on_picked=self._on_file_picked,
        )

        alert_row = ctk.CTkFrame(card, fg_color="transparent")
        alert_row.pack(fill="x", padx=16, pady=(6, 4))
        self._scale_alert = ctk.CTkLabel(
            alert_row,
            text="",
            font=FONTS["small"],
            text_color=PALETTE["warning_fg"],
            anchor="w",
        )
        self._scale_alert.pack(side="left", fill="x", expand=True)
        self._convert_now_btn = ctk.CTkButton(
            alert_row,
            text="Converter para 0–10 agora",
            width=190,
            height=26,
            fg_color=PALETTE["warning_fg"],
            hover_color="#78350F",
            command=self._apply_0_100_quick_fix,
        )

        opts1 = ctk.CTkFrame(card, fg_color="transparent")
        opts1.pack(fill="x", padx=16, pady=(4, 8))
        for col in range(3):
            opts1.grid_columnconfigure(col, weight=1, uniform="gds_cols")

        self._grade_col_var = ctk.StringVar(value="")
        self._freq_col_var = ctk.StringVar(value="")
        self._mention_col_var = ctk.StringVar(value="")
        ctk.CTkLabel(opts1, text="Coluna de nota:", font=FONTS["small"], anchor="w").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        ctk.CTkLabel(opts1, text="Coluna de frequência:", font=FONTS["small"], anchor="w").grid(
            row=0, column=1, sticky="w", padx=4
        )
        ctk.CTkLabel(opts1, text="Coluna de menção:", font=FONTS["small"], anchor="w").grid(
            row=0, column=2, sticky="w", padx=(8, 0)
        )
        self._grade_cb = ctk.CTkComboBox(
            opts1,
            variable=self._grade_col_var,
            values=[],
            state="readonly",
            command=lambda _v: self._refresh_ready(),
        )
        self._grade_cb.grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(2, 0))
        self._freq_cb = ctk.CTkComboBox(opts1, variable=self._freq_col_var, values=[], state="readonly")
        self._freq_cb.grid(row=1, column=1, sticky="ew", padx=4, pady=(2, 0))
        self._mention_cb = ctk.CTkComboBox(opts1, variable=self._mention_col_var, values=[], state="readonly")
        self._mention_cb.grid(row=1, column=2, sticky="ew", padx=(8, 0), pady=(2, 0))

        opts2 = ctk.CTkFrame(card, fg_color="transparent")
        opts2.pack(fill="x", padx=16, pady=(0, 8))
        self._scale_label_var = ctk.StringVar(value=_SCALE_MODE_TO_LABEL["manter_0_10"])
        ctk.CTkLabel(opts2, text="Escala:", font=FONTS["small"]).pack(side="left", padx=(0, 4))
        ctk.CTkComboBox(
            opts2,
            variable=self._scale_label_var,
            values=list(_SCALE_LABEL_TO_MODE.keys()),
            width=245,
            state="readonly",
        ).pack(side="left", padx=(0, 14))
        self._tol_var = ctk.StringVar(value="0.1")
        ctk.CTkLabel(opts2, text="Arredondar até (décimos):", font=FONTS["small"]).pack(
            side="left", padx=(0, 4)
        )
        ctk.CTkEntry(opts2, textvariable=self._tol_var, width=56).pack(side="left", padx=(0, 14))
        self._min_freq_var = ctk.StringVar(value="75.0")
        ctk.CTkLabel(opts2, text="Freq. mín. (%):", font=FONTS["small"]).pack(side="left", padx=(0, 4))
        ctk.CTkEntry(opts2, textvariable=self._min_freq_var, width=56).pack(side="left")

        ctk.CTkLabel(
            card, text="2. Arquivo final de saída", font=FONTS["body_bold"], text_color=PALETTE["text"]
        ).pack(anchor="w", padx=16, pady=(6, 4))
        out_row = ctk.CTkFrame(card, fg_color="transparent")
        out_row.pack(fill="x", padx=16, pady=(0, 12))
        ctk.CTkEntry(
            out_row,
            textvariable=self._out_var,
            placeholder_text="Definido automaticamente ao abrir a planilha...",
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            out_row,
            text="Escolher",
            width=105,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=self._pick_output_file,
        ).pack(side="left")

    def _build_preview_section(self) -> None:
        prev_btn_row = ctk.CTkFrame(self.body_frame, fg_color="transparent")
        prev_btn_row.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 4))
        ctk.CTkButton(
            prev_btn_row,
            text="Gerar prévia de arredondamentos",
            command=self._run_preview,
            fg_color=PALETTE["accent"],
            hover_color="#1D4ED8",
            width=230,
        ).pack(side="left")
        self._summary_lbl = ctk.CTkLabel(
            prev_btn_row, text="", font=FONTS["body_bold"], text_color=PALETTE["primary"]
        )
        self._summary_lbl.pack(side="left", padx=12)

        hint = ctk.CTkLabel(
            self.body_frame,
            text="Dica: dê duplo clique em um aluno abaixo para alternar entre aplicar ou ignorar o arredondamento.",
            font=FONTS["small"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        )
        hint.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 4))

        self._preview_table = PreviewTable(self.body_frame, height=8)
        self._preview_table.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 12))
        self._preview_table.bind_row_double_click(self._toggle_excluded_at)
        Tooltip(self._preview_table, "Duplo clique em uma linha para incluir ou ignorar o arredondamento.")

    def prefill_file(self, path_str: str) -> None:
        if path_str and Path(path_str).exists():
            self._file_var.set(path_str)
            self._on_file_picked(path_str)

    def _pick_output_file(self) -> None:
        default_name = (
            Path(self._out_var.get()).name if self._out_var.get().strip() else "Notas_FINAL_FECHAMENTO.xlsx"
        )
        chosen = filedialog.asksaveasfilename(
            title="Salvar planilha final de fechamento",
            defaultextension=".xlsx",
            initialfile=default_name,
            filetypes=[("Planilha Excel", "*.xlsx")],
        )
        if chosen:
            self._out_var.set(chosen)

    def _refresh_ready(self) -> None:
        err = self._presenter.validate_before_export(self._grade_col_var.get())
        self.set_action_ready(err is None, err or "")

    def _apply_0_100_quick_fix(self) -> None:
        self._scale_label_var.set(_SCALE_MODE_TO_LABEL["converter_0_100_para_0_10"])
        self._run_preview()

    def _on_file_picked(self, chosen: str) -> None:
        try:
            self.clear_error()
            p = Path(chosen)
            cols = self._presenter.load_file(p)
            self._grade_cb.configure(values=cols)
            self._freq_cb.configure(values=cols)
            self._mention_cb.configure(values=cols)

            detected = detect_gds_columns(cols)
            self._grade_col_var.set(detected.get("grade", cols[0] if cols else ""))
            self._freq_col_var.set(detected.get("frequency", ""))
            self._mention_col_var.set(detected.get("mention", ""))
            self._detected_id_col = detected.get("id", "matricula")
            self._detected_name_col = detected.get("name", "nome")
            self._out_var.set(str(p.with_name(f"{p.stem}_FINAL_FECHAMENTO.xlsx")))
            self._excluded.clear()
            self._refresh_ready()
            if self._grade_col_var.get():
                self._run_preview()
        except Exception as exc:
            self.show_error(translate_exception(exc))

    def _render_preview_table(self) -> None:
        preview = self._last_preview
        if preview is None:
            return
        self._candidate_row_indices = [ev.row_index for ev in preview.rounding_candidates]
        cand_df = pd.DataFrame(
            [
                {
                    "APLICAR": "✗ Ignorar" if ev.row_index in self._excluded else "✓ Sim",
                    "MATRÍCULA": ev.student_id,
                    "NOME": ev.student_name,
                    "FREQ_%": str(ev.frequency),
                    "NOTA_ORIG": str(ev.original_grade),
                    "NOTA_FINAL": f"{ev.display_final_grade:.2f}",
                    "MENÇÃO": f"{ev.previous_mention} → {ev.final_mention}",
                    "DELTA": f"+{ev.delta_0_10}",
                }
                for ev in preview.rounding_candidates
            ]
        )
        self._preview_table.load_dataframe(cand_df, max_rows=100)

    def _toggle_excluded_at(self, table_pos: int) -> None:
        if not (0 <= table_pos < len(self._candidate_row_indices)):
            return
        row_idx = self._candidate_row_indices[table_pos]
        if row_idx in self._excluded:
            self._excluded.discard(row_idx)
        else:
            self._excluded.add(row_idx)
        self._render_preview_table()
        self._refresh_summary()

    def _refresh_summary(self) -> None:
        preview = self._last_preview
        if preview is None:
            return
        min_freq = parse_decimal(self._min_freq_var.get(), default=Decimal("75.0"))
        blocked = count_blocked_by_frequency(preview, min_freq)
        total_cand = len(preview.rounding_candidates)
        active = total_cand - len(self._excluded & set(self._candidate_row_indices))
        self._summary_lbl.configure(
            text=f"{active}/{total_cand} elegível(is) ativo(s)  |  "
            f"{blocked} bloqueado(s) por frequência < {min_freq}%"
        )

    def _run_preview(self) -> None:
        try:
            self.clear_error()
            scale_mode = _SCALE_LABEL_TO_MODE.get(self._scale_label_var.get(), "manter_0_10")
            opts = ClosingOptions(
                grade_column=self._grade_col_var.get(),
                frequency_column=self._freq_col_var.get() or "Frequencia (%)",
                mention_column=self._mention_col_var.get() or "Mencao",
                id_column=self._detected_id_col,
                name_column=self._detected_name_col,
                scale_mode=scale_mode,
                rounding_tolerance=parse_decimal(self._tol_var.get(), default=Decimal("0.1")),
                min_frequency=parse_decimal(self._min_freq_var.get(), default=Decimal("75.0")),
            )
            self._last_options = opts
            preview = self._presenter.preview(
                grade_column=opts.grade_column,
                frequency_column=opts.frequency_column,
                mention_column=opts.mention_column,
                id_column=opts.id_column,
                name_column=opts.name_column,
                scale_mode=opts.scale_mode,
                tolerance_str=self._tol_var.get(),
                min_frequency_str=self._min_freq_var.get(),
            )
            self._last_preview = preview
            if preview.probable_0_100_detected and opts.scale_mode == "manter_0_10":
                self._scale_alert.configure(
                    text="Atenção: encontramos notas acima de 10. Se estiverem na escala 0–100, converta agora:"
                )
                self._convert_now_btn.pack(side="right", padx=(8, 0))
            else:
                self._scale_alert.configure(text="")
                self._convert_now_btn.pack_forget()

            self._render_preview_table()
            self._refresh_summary()
            self._refresh_ready()
        except Exception as exc:
            self.show_error(translate_exception(exc))

    def _export(self) -> None:
        try:
            self.clear_error()
            err = self._presenter.validate_before_export(self._grade_col_var.get())
            if err is not None:
                raise ValueError(err)
            if self._last_options is None:
                self._run_preview()
            options = self._last_options
            if options is None or self._presenter.file_path is None:
                raise ValueError("Execute a prévia antes de exportar.")
            out_str = self._out_var.get().strip()
            out_path = (
                Path(out_str)
                if out_str
                else self._presenter.file_path.with_name(
                    f"{self._presenter.file_path.stem}_FINAL_FECHAMENTO.xlsx"
                )
            )
            result, saved = self._presenter.apply_and_export(
                options, out_path, excluded_row_indices=self._excluded
            )
            self._last_output = str(saved)
            if self._open_btn is not None:
                self._open_btn.configure(state="normal")
            if self._status_lbl is not None:
                self._status_lbl.configure(
                    text=f"Salvo! {result.stats['arredondamentos_aplicados']} arredondamento(s) aplicado(s)."
                )
        except Exception as exc:
            self.show_error(translate_exception(exc))
