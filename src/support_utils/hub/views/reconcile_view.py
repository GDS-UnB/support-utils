"""Tela minimalista para reconciliacao multi-sinal de duas bases."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from support_utils.core.os_utils import open_path_cross_platform
from support_utils.hub.components import ErrorCard, HelpDialog, ProgressPanel
from support_utils.hub.presenters import FriendlyError, ReconcilePresenter, TaskRunner
from support_utils.hub.theme import FONTS, PALETTE, SPACING


class ReconcileView(ctk.CTkScrollableFrame):
    """Executa reconciliacao multi-sinal com opcao de seguir para aprovacao."""

    def __init__(
        self,
        master: Any,
        on_send_to_approval: Callable[[str, str], None] | None = None,
    ) -> None:
        super().__init__(master, fg_color=PALETTE["bg"])
        self._presenter = ReconcilePresenter()
        self._runner = TaskRunner()
        self._on_send_to_approval = on_send_to_approval
        self._error_widget: ErrorCard | None = None
        self._last_report = ""

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=SPACING["page_pad"], pady=(SPACING["page_pad"], 4))
        ctk.CTkLabel(
            header, text="Cruzar e Corrigir Planilhas", font=FONTS["title"], text_color=PALETTE["text"]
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
            text="Encontre correspondencias entre duas bases usando ID, e-mail, nome e lista oficial anti-colisao.",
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

        self._principal_var = ctk.StringVar()
        self._candidate_var = ctk.StringVar()
        self._ref_var = ctk.StringVar()
        self._out_var = ctk.StringVar()
        self._report_name_var = ctk.StringVar(value="Reconciliacao_Bases.xlsx")
        for var in (self._principal_var, self._candidate_var, self._out_var):
            var.trace_add("write", lambda *_: self._refresh_state())

        self._file_row(card, "1. Base Principal (registros a conciliar/corrigir)", self._principal_var)
        self._file_row(card, "2. Base Candidata (onde buscar os dados)", self._candidate_var)
        self._file_row(card, "3. Lista Oficial anti-colisao (opcional)", self._ref_var)
        self._dir_row(card, "4. Pasta de saida do relatorio", self._out_var)

        opts = ctk.CTkFrame(card, fg_color="transparent")
        opts.pack(fill="x", padx=16, pady=(6, 14))
        self._filter_active_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            opts, text="Priorizar apenas candidatos ativos (valor/nota > 0)", variable=self._filter_active_var
        ).pack(side="left", padx=(0, 16))
        self._gds_preset_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            opts, text="Usar preset Disciplina GDS (SR x Metabase)", variable=self._gds_preset_var
        ).pack(side="left")

        action_row = ctk.CTkFrame(self, fg_color="transparent")
        action_row.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 10))
        self._run_btn = ctk.CTkButton(
            action_row,
            text="Executar reconciliacao",
            command=self._execute,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            state="disabled",
            width=190,
        )
        self._run_btn.pack(side="right")
        self._approve_btn = ctk.CTkButton(
            action_row,
            text="Aprovar e corrigir base →",
            command=self._go_approve,
            fg_color=PALETTE["accent"],
            hover_color="#1D4ED8",
            state="disabled",
            width=195,
        )
        self._approve_btn.pack(side="right", padx=(0, 10))
        self._open_btn = ctk.CTkButton(
            action_row,
            text="Abrir relatorio",
            command=lambda: open_path_cross_platform(Path(self._last_report)) if self._last_report else None,
            fg_color=PALETTE["success_fg"],
            hover_color="#14532D",
            state="disabled",
            width=130,
        )
        self._open_btn.pack(side="right", padx=(0, 10))

        self._error_slot = ctk.CTkFrame(self, fg_color="transparent")
        self._error_slot.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 8))

        self._progress = ProgressPanel(self, on_cancel=self._runner.cancel)
        self._progress.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 20))

    def _file_row(self, parent: Any, label: str, var: ctk.StringVar) -> None:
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
                if var is self._principal_var and not self._out_var.get().strip():
                    self._out_var.set(str(Path(chosen).parent / "reconciliacao_output"))

        ctk.CTkButton(
            row,
            text="Escolher",
            width=100,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=_pick,
        ).pack(side="left")

    def _dir_row(self, parent: Any, label: str, var: ctk.StringVar) -> None:
        ctk.CTkLabel(parent, text=label, font=FONTS["body_bold"]).pack(anchor="w", padx=16, pady=(10, 4))
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=16)
        ctk.CTkEntry(row, textvariable=var).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            row,
            text="Escolher",
            width=100,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=lambda: var.set(filedialog.askdirectory(title=label) or var.get()),
        ).pack(side="left")

    def _refresh_state(self) -> None:
        err = self._presenter.validate_inputs(
            self._principal_var.get(), self._candidate_var.get(), self._out_var.get()
        )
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
        self._approve_btn.configure(state="disabled")
        self._progress.start("Executando reconciliacao multi-sinal...")

        p, c, r, o = (
            self._principal_var.get(),
            self._candidate_var.get(),
            self._ref_var.get(),
            self._out_var.get(),
        )
        flt = self._filter_active_var.get()
        gds = self._gds_preset_var.get()
        rname = self._report_name_var.get()

        self._runner.run_async(
            lambda cancel_ev: self._presenter.run(
                principal_path=p,
                candidate_path=c,
                reference_path=r,
                output_dir=o,
                report_name=rname,
                filter_active=flt,
                use_gds_sr_preset=gds,
                on_progress=lambda s, t, m: self.after(0, self._progress.update_progress, s, t, m),
                cancel_event=cancel_ev,
            ),
            lambda payload: self.after(0, self._on_done, payload),
            lambda ferr: self.after(0, self._on_error, ferr),
        )

    def _on_done(self, payload: Any) -> None:
        result, saved = payload
        self._refresh_state()
        self._last_report = str(saved)
        self._open_btn.configure(state="normal")
        self._approve_btn.configure(state="normal")
        st = result.stats
        self._progress.finish(
            f"Concluido! Confirmados: {st['confirmados_total']} | "
            f"Revisao: {st['revisao_manual_registros']} | Sem par: {st['sem_correspondencia_total']}",
            ok=True,
        )

    def _on_error(self, err: FriendlyError) -> None:
        self._refresh_state()
        self._progress.finish("Falha na reconciliacao.", ok=False)
        self._show_error(err)

    def _go_approve(self) -> None:
        if self._on_send_to_approval and self._last_report:
            self._on_send_to_approval(self._principal_var.get(), self._last_report)

    def _show_help(self) -> None:
        HelpDialog(
            self,
            "Cruzar e Corrigir Planilhas",
            "• Base Principal: tabela de partida (ex: alunos com SR ou lista de presenca).\n"
            "• Base Candidata: onde o sistema procura correspondencias (ex: Metabase ou lista oficial).\n"
            "• Lista Oficial: opcional — impede associar por engano a matricula de outra pessoa matriculada.\n\n"
            "Ao terminar, voce pode abrir o relatorio Excel completo ou clicar em 'Aprovar e corrigir base' "
            "para ja gerar a tabela final corrigida.",
        )
