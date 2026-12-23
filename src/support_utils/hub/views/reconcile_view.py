"""Tela minimalista para reconciliacao multi-sinal de duas bases."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import customtkinter as ctk

from support_utils.hub.presenters import FriendlyError, ReconcilePresenter
from support_utils.hub.theme import PALETTE
from support_utils.hub.views.base_view import BaseModuleView


class ReconcileView(BaseModuleView):
    """Executa reconciliacao multi-sinal com opcao de seguir para aprovacao."""

    def __init__(
        self,
        master: Any,
        on_send_to_approval: Callable[[str, str], None] | None = None,
    ) -> None:
        super().__init__(master)
        self._presenter = ReconcilePresenter()
        self._on_send_to_approval = on_send_to_approval

        self.build_header(
            title="Cruzar e Corrigir Planilhas",
            subtitle="Encontre correspondencias entre duas bases usando ID, e-mail, nome e lista oficial anti-colisao.",
            help_title="Cruzar e Corrigir Planilhas",
            help_text=(
                "• Base Principal: tabela de partida (ex: alunos com SR ou lista de presenca).\n"
                "• Base Candidata: onde o sistema procura correspondencias (ex: Metabase ou lista oficial).\n"
                "• Lista Oficial: opcional — impede associar por engano a matricula de outra pessoa matriculada.\n\n"
                "Ao terminar, voce pode abrir o relatorio Excel completo ou clicar em 'Aprovar e corrigir base' "
                "para ja gerar a tabela final corrigida."
            ),
        )

        card = self.create_card()
        self._principal_var = ctk.StringVar()
        self._candidate_var = ctk.StringVar()
        self._ref_var = ctk.StringVar()
        self._out_var = ctk.StringVar()
        self._report_name_var = ctk.StringVar(value="Reconciliacao_Bases.xlsx")
        for var in (self._principal_var, self._candidate_var, self._out_var):
            var.trace_add("write", lambda *_: self._refresh_state())

        def _default_out(chosen: str) -> None:
            if not self._out_var.get().strip():
                self._out_var.set(str(Path(chosen).parent / "reconciliacao_output"))

        self.add_file_picker_row(
            card,
            "1. Base Principal (registros a conciliar/corrigir)",
            self._principal_var,
            on_picked=_default_out,
        )
        self.add_file_picker_row(card, "2. Base Candidata (onde buscar os dados)", self._candidate_var)
        self.add_file_picker_row(card, "3. Lista Oficial anti-colisao (opcional)", self._ref_var)
        self.add_dir_picker_row(card, "4. Pasta de saida do relatorio", self._out_var)

        opts = ctk.CTkFrame(card, fg_color="transparent")
        opts.pack(fill="x", padx=16, pady=(10, 14))
        self._filter_active_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            opts, text="Priorizar apenas candidatos ativos (valor/nota > 0)", variable=self._filter_active_var
        ).pack(side="left", padx=(0, 16))
        self._gds_preset_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            opts, text="Usar preset Disciplina GDS (SR x Metabase)", variable=self._gds_preset_var
        ).pack(side="left")

        action_row = self.build_action_bar(
            run_text="Executar reconciliacao",
            on_run=self._execute,
            open_text="Abrir relatorio",
            run_width=190,
            open_width=130,
        )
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

    def _refresh_state(self) -> None:
        if self._run_btn is not None:
            err = self._presenter.validate_inputs(
                self._principal_var.get(), self._candidate_var.get(), self._out_var.get()
            )
            self._run_btn.configure(state="normal" if err is None else "disabled")

    def _execute(self) -> None:
        self.clear_error()
        if self._run_btn is not None:
            self._run_btn.configure(state="disabled")
        if self._open_btn is not None:
            self._open_btn.configure(state="disabled")
        self._approve_btn.configure(state="disabled")
        if self._progress is not None:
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
                on_progress=lambda s, t, m: (
                    self.after(0, self._progress.update_progress, s, t, m)
                    if self._progress is not None
                    else None
                ),
                cancel_event=cancel_ev,
            ),
            lambda payload: self.after(0, self._on_done, payload),
            lambda ferr: self.after(0, self._on_error, ferr),
        )

    def _on_done(self, payload: Any) -> None:
        result, saved = payload
        self._refresh_state()
        self._last_output = str(saved)
        if self._open_btn is not None:
            self._open_btn.configure(state="normal")
        self._approve_btn.configure(state="normal")
        st = result.stats
        if self._progress is not None:
            self._progress.finish(
                f"Concluido! Confirmados: {st['confirmados_total']} | "
                f"Revisao: {st['revisao_manual_registros']} | Sem par: {st['sem_correspondencia_total']}",
                ok=True,
            )

    def _on_error(self, err: FriendlyError) -> None:
        self._refresh_state()
        if self._progress is not None:
            self._progress.finish("Falha na reconciliacao.", ok=False)
        self.show_error(err, on_retry=self._execute)

    def _go_approve(self) -> None:
        if self._on_send_to_approval and self._last_output:
            self._on_send_to_approval(self._principal_var.get(), self._last_output)
