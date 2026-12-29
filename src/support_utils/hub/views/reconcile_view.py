"""Tela minimalista para reconciliacao multi-sinal de duas bases."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import customtkinter as ctk

from support_utils.hub.components import Tooltip
from support_utils.hub.presenters import FriendlyError, ReconcilePresenter
from support_utils.hub.presenters.workers import run_reconcile_worker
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
                "Opcoes de execucao:\n"
                "• Priorizar apenas candidatos ativos (valor/nota > 0):\n"
                "  O que faz: foca o cruzamento principal em registros com nota/pontuacao maior que zero e "
                "envia cadastros zerados ou inativos para verificacao secundaria ('Registro Inativo Localizado').\n"
                "  Quando marcar: planilhas com nota, pontuacao ou atividade numerica (evita ruido de contas vazias).\n"
                "  Quando deixar desmarcado: listas gerais sem coluna de nota/pontuacao (ex: listas de presenca).\n\n"
                "• Usar preset Disciplina GDS (SR x Metabase):\n"
                "  O que faz: aplica o mapeamento pronto da disciplina GDS/UnB (matricula/matricula_limpa, "
                "NotaFinal, nota_parcial_100, nota_parcial_10, qtd_quizzes_realizados, semanas_reportadas, "
                "total_reportes) e ATIVA automaticamente a priorizacao de candidatos ativos por nota ou atividade no app.\n"
                "  Quando marcar: cruzamento de alunos com SR no SIGAA x exportacao do Metabase.\n"
                "  Quando deixar desmarcado: cruzamento generico entre outras planilhas.\n\n"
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
        self._saved_filter_active = False
        self._filter_active_chk = ctk.CTkCheckBox(
            opts, text="Priorizar apenas candidatos ativos (valor/nota > 0)", variable=self._filter_active_var
        )
        self._filter_active_chk.pack(side="left", padx=(0, 16))
        Tooltip(
            self._filter_active_chk,
            "Prioriza registros com nota/valor > 0 no cruzamento principal e envia cadastros zerados para "
            "verificacao secundaria. Deixe desmarcado em listas sem coluna de nota (ex: presenca).",
        )
        self._gds_preset_var = ctk.BooleanVar(value=False)
        self._gds_preset_chk = ctk.CTkCheckBox(
            opts,
            text="Usar preset Disciplina GDS (SR x Metabase)",
            variable=self._gds_preset_var,
            command=self._on_gds_preset_toggle,
        )
        self._gds_preset_chk.pack(side="left")
        Tooltip(
            self._gds_preset_chk,
            "Aplica o mapeamento pronto da disciplina GDS/UnB (NotaFinal, nota_parcial_100/10, quizzes e "
            "reportes) e ativa automaticamente a priorizacao de candidatos ativos.",
        )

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

    def _on_gds_preset_toggle(self) -> None:
        if self._gds_preset_var.get():
            self._saved_filter_active = self._filter_active_var.get()
            self._filter_active_var.set(True)
            self._filter_active_chk.configure(state="disabled")
        else:
            self._filter_active_var.set(self._saved_filter_active)
            self._filter_active_chk.configure(state="normal")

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

        self.run_background_task(
            start_message="Executando reconciliacao multi-sinal em processo isolado...",
            process_worker=run_reconcile_worker,
            process_kwargs={
                "principal_path": self._principal_var.get(),
                "candidate_path": self._candidate_var.get(),
                "reference_path": self._ref_var.get(),
                "output_dir": self._out_var.get(),
                "report_name": self._report_name_var.get(),
                "filter_active": self._filter_active_var.get(),
                "use_gds_sr_preset": self._gds_preset_var.get(),
            },
            on_done=self._on_done,
            on_error=self._on_error,
            on_cancelled=self._on_cancelled,
        )

    def _on_cancelled(self, message: str) -> None:
        self._refresh_state()
        if self._progress is not None:
            self._progress.finish(message, ok=False, cancelled=True)

    def _on_done(self, payload: Any) -> None:
        stats, saved = payload
        self._refresh_state()
        self._last_output = str(saved)
        if self._open_btn is not None:
            self._open_btn.configure(state="normal")
        self._approve_btn.configure(state="normal")
        if self._progress is not None:
            self._progress.finish(
                f"Concluido! Confirmados: {stats['confirmados_total']} | "
                f"Revisao: {stats['revisao_manual_registros']} | Sem par: {stats['sem_correspondencia_total']}",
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
