"""Tela minimalista para reconciliação multi-sinal de duas bases."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import customtkinter as ctk

from support_utils.hub.components import Tooltip
from support_utils.hub.presenters import FriendlyError, ReconcilePresenter
from support_utils.hub.presenters.workers import run_reconcile_worker
from support_utils.hub.theme import FONTS, PALETTE
from support_utils.hub.views.base_view import BaseModuleView


class ReconcileView(BaseModuleView):
    """Executa reconciliação multi-sinal com relatório nomeável e opção de seguir para aprovação."""

    def __init__(
        self,
        master: Any,
        on_send_to_approval: Callable[[str, str], None] | None = None,
        on_running_change: Callable[[bool], None] | None = None,
    ) -> None:
        super().__init__(master, on_running_change=on_running_change)
        self._presenter = ReconcilePresenter()
        self._on_send_to_approval = on_send_to_approval
        self._report_name_touched = False

        self.build_header(
            title="Cruzar e Corrigir Planilhas",
            subtitle="Encontre correspondências entre duas bases usando ID, e-mail, nome e lista oficial anti-colisão.",
            help_title="Cruzar e Corrigir Planilhas",
            help_text=(
                "• Base Principal: tabela de partida (ex.: alunos com SR ou lista de presença).\n"
                "• Base Candidata: onde o sistema procura correspondências (ex.: Metabase ou lista oficial).\n"
                "• Lista Oficial: opcional — impede associar por engano a matrícula de outra pessoa matriculada.\n\n"
                "Opções de execução:\n"
                "• Priorizar apenas candidatos ativos (valor/nota > 0):\n"
                "  Foca o cruzamento principal em registros com nota/pontuação maior que zero e "
                "envia cadastros zerados ou inativos para verificação secundária ('Registro Inativo Localizado').\n"
                "  Deixe desmarcado em listas gerais sem coluna de nota (ex.: listas de presença).\n\n"
                "• Usar preset Disciplina GDS (SR × Metabase):\n"
                "  Aplica o mapeamento pronto da disciplina GDS/UnB (matricula/matricula_limpa, NotaFinal, "
                "nota_parcial_100/10, quizzes, semanas_reportadas e total_reportes) e ATIVA automaticamente "
                "a priorização de candidatos ativos por nota ou atividade no app.\n\n"
                "Ao terminar, abra o relatório Excel completo ou clique em 'Aprovar e corrigir base →'."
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

        def _on_principal_picked(chosen: str) -> None:
            p = Path(chosen)
            if not self._out_var.get().strip():
                self._out_var.set(str(p.parent / "reconciliacao_output"))
            if not self._report_name_touched:
                self._report_name_var.set(f"Reconciliacao_{p.stem}.xlsx")

        self.add_file_picker_row(
            card,
            "1. Base Principal (registros a conciliar/corrigir)",
            self._principal_var,
            on_picked=_on_principal_picked,
        )
        self.add_file_picker_row(card, "2. Base Candidata (onde buscar os dados)", self._candidate_var)

        ref_row = self.add_file_picker_row(
            card, "3. Lista Oficial anti-colisão (opcional)", self._ref_var
        )
        clear_ref_btn = ctk.CTkButton(
            ref_row,
            text="Limpar",
            width=74,
            fg_color="transparent",
            border_width=1,
            border_color=PALETTE["border"],
            text_color=PALETTE["text_muted"],
            hover_color=PALETTE["error_bg"],
            command=lambda: self._ref_var.set(""),
        )
        clear_ref_btn.pack(side="left", padx=(6, 0))
        Tooltip(clear_ref_btn, "Remover Lista Oficial opcional")

        self.add_dir_picker_row(card, "4. Pasta de saída do relatório", self._out_var)

        ctk.CTkLabel(
            card,
            text="5. Nome do arquivo de relatório (.xlsx)",
            font=FONTS["body_bold"],
            text_color=PALETTE["text"],
        ).pack(anchor="w", padx=16, pady=(10, 4))
        name_entry = ctk.CTkEntry(
            card, textvariable=self._report_name_var, placeholder_text="Ex.: Reconciliacao_Turma_A.xlsx"
        )
        name_entry.pack(fill="x", padx=16, pady=(0, 6))
        name_entry.bind("<Key>", lambda _e: setattr(self, "_report_name_touched", True), add="+")

        opts = ctk.CTkFrame(card, fg_color="transparent")
        opts.pack(fill="x", padx=16, pady=(6, 14))

        self._filter_active_var = ctk.BooleanVar(value=False)
        self._saved_filter_active = False
        self._filter_active_chk = ctk.CTkCheckBox(
            opts, text="Priorizar apenas candidatos ativos (valor/nota > 0)", variable=self._filter_active_var
        )
        self._filter_active_chk.pack(anchor="w", pady=(2, 0))
        ctk.CTkLabel(
            opts,
            text="Ignora contas zeradas no match principal (envia para aba secundária). Desmarque em listas de presença.",
            font=FONTS["small"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        ).pack(anchor="w", padx=(28, 0), pady=(0, 8))
        Tooltip(
            self._filter_active_chk,
            "Prioriza registros com nota/valor > 0 no cruzamento principal e envia cadastros zerados para "
            "verificação secundária.",
        )

        self._gds_preset_var = ctk.BooleanVar(value=False)
        self._gds_preset_chk = ctk.CTkCheckBox(
            opts,
            text="Usar preset Disciplina GDS (SR × Metabase)",
            variable=self._gds_preset_var,
            command=self._on_gds_preset_toggle,
        )
        self._gds_preset_chk.pack(anchor="w", pady=(2, 0))
        ctk.CTkLabel(
            opts,
            text="Aplica mapeamento pronto da disciplina (NotaFinal, quizzes, reportes) e ativa candidatos ativos automaticamente.",
            font=FONTS["small"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        ).pack(anchor="w", padx=(28, 0), pady=(0, 2))
        Tooltip(
            self._gds_preset_chk,
            "Aplica o mapeamento pronto da disciplina GDS/UnB e ativa automaticamente a priorização de candidatos ativos.",
        )

        action_row = self.build_action_bar(
            run_text="Executar reconciliação",
            on_run=self._execute,
            open_text="Abrir relatório",
            run_width=190,
            open_width=130,
            initial_hint="Selecione a Base Principal, a Base Candidata e a pasta de saída.",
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
        err = self._presenter.validate_inputs(
            self._principal_var.get(), self._candidate_var.get(), self._out_var.get()
        )
        self.set_action_ready(err is None, err or "")

    def _execute(self) -> None:
        self.clear_error()
        if self._run_btn is not None:
            self._run_btn.configure(state="disabled")
        if self._open_btn is not None:
            self._open_btn.configure(state="disabled")
        self._approve_btn.configure(state="disabled")

        self.run_background_task(
            start_message="Executando reconciliação multi-sinal em processo isolado...",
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
                f"Concluído! Confirmados: {stats['confirmados_total']} | "
                f"Revisão: {stats['revisao_manual_registros']} | Sem par: {stats['sem_correspondencia_total']}",
                ok=True,
            )

    def _on_error(self, err: FriendlyError) -> None:
        self._refresh_state()
        if self._progress is not None:
            self._progress.finish("Falha na reconciliação.", ok=False)
        self.show_error(err, on_retry=self._execute)

    def _go_approve(self) -> None:
        if self._on_send_to_approval and self._last_output:
            self._on_send_to_approval(self._principal_var.get(), self._last_output)
