"""Tela de aprovacao interativa e geracao da tabela base corrigida."""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from support_utils.core.os_utils import open_path_cross_platform
from support_utils.hub.components import ErrorCard, HelpDialog
from support_utils.hub.presenters import ApprovalPresenter, FriendlyError, translate_exception
from support_utils.hub.theme import FONTS, PALETTE, SPACING
from support_utils.reconciler import FieldUpdateSpec


class ApprovalView(ctk.CTkScrollableFrame):
    """Recebe tabela base + relatorio de reconciliacao e gera versao final corrigida."""

    def __init__(self, master: Any) -> None:
        super().__init__(master, fg_color=PALETTE["bg"])
        self._presenter = ApprovalPresenter()
        self._error_widget: ErrorCard | None = None
        self._last_output = ""

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=SPACING["page_pad"], pady=(SPACING["page_pad"], 4))
        ctk.CTkLabel(
            header, text="Aprovar e Gerar Base Corrigida", font=FONTS["title"], text_color=PALETTE["text"]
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
            text="Aprove em lote os casos de alta confianca, decida os ambiguos e gere a planilha pronta para envio.",
            font=FONTS["subtitle"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=SPACING["page_pad"], pady=(0, 14))

        # Carregamento
        card = ctk.CTkFrame(
            self,
            fg_color=PALETTE["surface"],
            border_color=PALETTE["border"],
            border_width=1,
            corner_radius=12,
        )
        card.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 12))

        self._base_var = ctk.StringVar()
        self._reconc_var = ctk.StringVar()
        self._key_col_var = ctk.StringVar()
        self._target_col_var = ctk.StringVar()
        self._source_col_var = ctk.StringVar()

        self._pick_row(
            card, "1. Tabela Base (sera usada como molde sem ser alterada)", self._base_var, self._load_base
        )
        self._pick_row(
            card, "2. Relatorio Excel da reconciliacao (.xlsx)", self._reconc_var, self._load_reconc
        )

        map_row = ctk.CTkFrame(card, fg_color="transparent")
        map_row.pack(fill="x", padx=16, pady=(8, 14))
        ctk.CTkLabel(map_row, text="Chave na base:", font=FONTS["small"]).pack(side="left", padx=(0, 4))
        self._key_cb = ctk.CTkComboBox(map_row, variable=self._key_col_var, values=[], width=130)
        self._key_cb.pack(side="left", padx=(0, 14))
        ctk.CTkLabel(map_row, text="Atualizar coluna da base:", font=FONTS["small"]).pack(
            side="left", padx=(0, 4)
        )
        self._tgt_cb = ctk.CTkComboBox(map_row, variable=self._target_col_var, values=[], width=140)
        self._tgt_cb.pack(side="left", padx=(0, 14))
        ctk.CTkLabel(map_row, text="Com o valor de:", font=FONTS["small"]).pack(side="left", padx=(0, 4))
        self._src_cb = ctk.CTkComboBox(map_row, variable=self._source_col_var, values=[], width=155)
        self._src_cb.pack(side="left")

        # Barra de controle + resumo
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 6))
        self._counts_lbl = ctk.CTkLabel(
            bar,
            text="Carregue os arquivos acima para revisar as decisoes.",
            font=FONTS["body_bold"],
            text_color=PALETTE["primary"],
        )
        self._counts_lbl.pack(side="left")
        ctk.CTkButton(
            bar,
            text="Desfazer ultima",
            width=120,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=self._undo,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            bar,
            text="Aprovar todos alta confianca",
            width=195,
            fg_color=PALETTE["success_fg"],
            hover_color="#14532D",
            command=self._approve_all_high,
        ).pack(side="right")

        self._list_frame = ctk.CTkFrame(
            self,
            fg_color=PALETTE["surface"],
            border_color=PALETTE["border"],
            border_width=1,
            corner_radius=12,
        )
        self._list_frame.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 12))

        self._error_slot = ctk.CTkFrame(self, fg_color="transparent")
        self._error_slot.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 8))

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 20))
        self._export_btn = ctk.CTkButton(
            footer,
            text="Gerar Planilha Final Corrigida",
            command=self._export,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            width=220,
        )
        self._export_btn.pack(side="right")
        self._open_btn = ctk.CTkButton(
            footer,
            text="Abrir planilha gerada",
            command=lambda: open_path_cross_platform(Path(self._last_output)) if self._last_output else None,
            fg_color=PALETTE["success_fg"],
            hover_color="#14532D",
            state="disabled",
            width=170,
        )
        self._open_btn.pack(side="right", padx=(0, 10))
        self._status_lbl = ctk.CTkLabel(
            footer, text="", font=FONTS["small"], text_color=PALETTE["success_fg"]
        )
        self._status_lbl.pack(side="left")

    def prefill_paths(self, base_path: str, reconc_path: str) -> None:
        if base_path and Path(base_path).exists():
            self._base_var.set(base_path)
            self._load_base(base_path)
        if reconc_path and Path(reconc_path).exists():
            self._reconc_var.set(reconc_path)
            self._load_reconc(reconc_path)

    def _pick_row(self, parent: Any, label: str, var: ctk.StringVar, on_load: Any) -> None:
        ctk.CTkLabel(parent, text=label, font=FONTS["body_bold"]).pack(anchor="w", padx=16, pady=(10, 4))
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=16)
        ctk.CTkEntry(row, textvariable=var).pack(side="left", fill="x", expand=True, padx=(0, 8))

        def _pick() -> None:
            chosen = filedialog.askopenfilename(
                title=label, filetypes=[("Planilhas CSV/Excel", "*.csv *.xlsx *.xlsm")]
            )
            if chosen:
                var.set(chosen)
                on_load(chosen)

        ctk.CTkButton(
            row,
            text="Escolher",
            width=100,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=_pick,
        ).pack(side="left")

    def _load_base(self, path_str: str) -> None:
        try:
            self._clear_error()
            cols = self._presenter.load_base(Path(path_str))
            self._key_cb.configure(values=cols)
            self._tgt_cb.configure(values=cols)
            if cols and not self._key_col_var.get():
                self._key_col_var.set(cols[0])
            if len(cols) > 1 and not self._target_col_var.get():
                self._target_col_var.set(cols[-1])
        except Exception as exc:
            self._show_error(translate_exception(exc))

    def _load_reconc(self, path_str: str) -> None:
        try:
            self._clear_error()
            self._presenter.load_reconciliation(Path(path_str), approve_high_confidence=True)
            src_cols = self._presenter.available_source_columns()
            self._src_cb.configure(values=src_cols)
            if src_cols and not self._source_col_var.get():
                self._source_col_var.set(src_cols[0])
            self._render_decisions()
        except Exception as exc:
            self._show_error(translate_exception(exc))

    def _render_decisions(self) -> None:
        for child in self._list_frame.winfo_children():
            child.destroy()

        counts = self._presenter.summary_counts()
        self._counts_lbl.configure(
            text=f"Alta confianca aprovados: {counts['alta_aprovados']}  |  "
            f"Manual aprovados: {counts['manual_aprovados']}  |  "
            f"Rejeitados: {counts['rejeitados']}  |  "
            f"Pendentes: {counts['pendentes']}"
        )

        if not self._presenter.decisions:
            ctk.CTkLabel(
                self._list_frame,
                text="Nenhuma decisao encontrada no relatorio.",
                text_color=PALETTE["text_muted"],
            ).pack(padx=16, pady=12)
            return

        for idx, dec in enumerate(self._presenter.decisions[:120]):
            bg = (
                PALETTE["success_bg"]
                if dec.decision == "APROVAR"
                else (PALETTE["error_bg"] if dec.decision == "REJEITAR" else PALETTE["warning_bg"])
            )
            row = ctk.CTkFrame(self._list_frame, fg_color=bg, corner_radius=8)
            row.pack(fill="x", padx=12, pady=3)
            tier_tag = "ALTA" if dec.source_tier == "ALTA_CONFIANCA" else "REVISAO"
            info = f"[{tier_tag}] {dec.target_key} — {dec.target_name}  ({dec.rule}, {dec.confidence:.0f}%)"
            ctk.CTkLabel(row, text=info, font=FONTS["small"], text_color=PALETTE["text"], anchor="w").pack(
                side="left", fill="x", expand=True, padx=10, pady=6
            )
            for label, val in [("Aprovar", "APROVAR"), ("Rejeitar", "REJEITAR"), ("Pendente", "PENDENTE")]:
                is_sel = dec.decision == val
                ctk.CTkButton(
                    row,
                    text=label,
                    width=72,
                    height=26,
                    fg_color=PALETTE["primary"] if is_sel else PALETTE["surface"],
                    text_color="#FFFFFF" if is_sel else PALETTE["text"],
                    command=lambda i=idx, v=val: self._set_decision(i, v),
                ).pack(side="left", padx=2, pady=4)

        if len(self._presenter.decisions) > 120:
            ctk.CTkLabel(
                self._list_frame,
                text=f"Mostrando 120 de {len(self._presenter.decisions)} registros. Demais seguem o status definido em lote/Excel.",
                font=FONTS["small"],
                text_color=PALETTE["text_muted"],
            ).pack(pady=6)

    def _set_decision(self, index: int, value: Any) -> None:
        self._clear_error()
        err_msg = self._presenter.set_decision(index, value)
        if err_msg:
            self._show_error(
                FriendlyError(
                    what_happened=err_msg,
                    how_to_fix="Cada registro da base pode receber apenas um candidato aprovado.",
                )
            )
            return
        self._render_decisions()

    def _approve_all_high(self) -> None:
        self._presenter.set_all_high_confidence(True)
        self._render_decisions()

    def _undo(self) -> None:
        if self._presenter.undo_last_decision():
            self._render_decisions()

    def _export(self) -> None:
        self._clear_error()
        try:
            assert self._presenter.base_path is not None
            default_out = self._presenter.base_path.with_name(
                f"{self._presenter.base_path.stem}_CORRIGIDA.xlsx"
            )
            updates = [
                FieldUpdateSpec(
                    target_column=self._target_col_var.get(),
                    source_column=self._source_col_var.get(),
                )
            ]
            result, saved = self._presenter.apply_and_export(
                key_column=self._key_col_var.get(),
                field_updates=updates,
                output_path=default_out,
            )
            self._last_output = str(saved)
            self._open_btn.configure(state="normal")
            self._status_lbl.configure(
                text=f"Salvo! {result.stats['registros_atualizados']} registro(s) atualizado(s)."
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
            "Aprovar e Gerar Base Corrigida",
            "1. Carregue a Tabela Base (ex: planilha de notas do semestre).\n"
            "2. Carregue o relatorio Excel gerado pelo Reconciliador.\n"
            "3. Escolha a coluna chave e qual coluna sera atualizada.\n"
            "4. Revise as aprovacoes e clique em 'Gerar Planilha Final Corrigida'.\n\n"
            "Uma aba 'Auditoria_Alteracoes' registra exatamente o que mudou em cada linha.",
        )
