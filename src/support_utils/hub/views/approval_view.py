"""Tela de aprovação interativa otimizada (in-place O(1), filtros, busca e paginação)."""

from __future__ import annotations

import contextlib
import functools
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from support_utils.hub.components import DecisionDetailDialog, Tooltip
from support_utils.hub.presenters import (
    ApprovalPresenter,
    DecisionDetail,
    DecisionFilterMode,
    FriendlyError,
    translate_exception,
)
from support_utils.hub.theme import FONTS, PALETTE, SPACING, NativeFontRegistry
from support_utils.hub.views.base_view import BaseModuleView
from support_utils.reconciler import DecisionValue, FieldUpdateSpec

_FILTER_LABELS: dict[str, DecisionFilterMode] = {
    "Revisão / Pend.": "revisao",
    "Todos": "todos",
    "Alta conf.": "alta",
    "Aprovados": "aprovados",
    "Rejeitados": "rejeitados",
}
_DECISION_ROW_COLORS: dict[str, str] = {
    "APROVAR": PALETTE["success_bg"],
    "REJEITAR": PALETTE["error_bg"],
    "PENDENTE": PALETTE["warning_bg"],
}
_DECISION_ACTIVE_BG: dict[str, str] = {
    "APROVAR": PALETTE["success_fg"],
    "REJEITAR": PALETTE["error_fg"],
    "PENDENTE": PALETTE["warning_fg"],
}


class ApprovalView(BaseModuleView):
    """Recebe tabela base + relatório da reconciliação com revisão instantânea e auditável."""

    PAGE_SIZE = 25

    def __init__(
        self,
        master: Any,
        on_send_to_gds: Callable[[str], None] | None = None,
        on_running_change: Callable[[bool], None] | None = None,
    ) -> None:
        super().__init__(master, on_running_change=on_running_change)
        self._presenter = ApprovalPresenter()
        self._on_send_to_gds = on_send_to_gds
        self._filter_mode: DecisionFilterMode = "revisao"
        self._current_page = 1
        self._search_job: str | None = None
        self._ordered_filtered_indices: list[int] = []
        self._row_refs: dict[int, tuple[tk.Frame, tk.Label, dict[DecisionValue, tk.Button]]] = {}

        self.build_header(
            title="Aprovar e Gerar Base Corrigida",
            subtitle="Revise casos ambíguos com rapidez, aprove em lote alta confiança e gere a planilha final.",
            help_title="Aprovar e Gerar Base Corrigida",
            help_text=(
                "1. Carregue a Tabela Base (ex.: planilha de notas do semestre).\n"
                "2. Carregue o relatório Excel gerado pelo Reconciliador.\n"
                "3. Escolha a chave, qual coluna será atualizada e o arquivo de saída.\n"
                "4. Use os filtros rápidos ('Revisão / Pend.') e a busca para localizar qualquer caso "
                "(mesmo quando houver mais de 120 registros).\n"
                "5. Clique no '?' ao lado de 'Aprovar' para comparar Original × Proposta e navegar "
                "em sequência com '← Anterior' / 'Próximo →'.\n\n"
                "Uma aba 'Auditoria_Alteracoes' registra exatamente o que mudou em cada linha."
            ),
        )

        self._build_inputs_card()
        self._build_toolbar()
        self._build_filter_bar()
        self._list_frame = self.create_card()
        ctk.CTkLabel(
            self._list_frame,
            text="Carregue a Tabela Base e o Relatório acima para revisar as decisões.",
            font=FONTS["small"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        ).pack(anchor="w", padx=16, pady=12)
        self._build_pager()
        self._build_actions()
        self._refresh_ready_state()

    def _build_inputs_card(self) -> None:
        card = self.create_card()
        self._base_var = ctk.StringVar()
        self._reconc_var = ctk.StringVar()
        self._out_var = ctk.StringVar()
        self._key_col_var = ctk.StringVar()
        self._target_col_var = ctk.StringVar()
        self._source_col_var = ctk.StringVar()

        self.add_file_picker_row(
            card,
            "1. Tabela Base (usada como molde sem ser alterada)",
            self._base_var,
            on_picked=self._load_base,
            compact=True,
        )
        self.add_file_picker_row(
            card,
            "2. Relatório Excel da reconciliação (.xlsx)",
            self._reconc_var,
            filetypes=(("Relatório Excel", "*.xlsx *.xlsm"),),
            on_picked=self._load_reconc,
            compact=True,
        )

        map_grid = ctk.CTkFrame(card, fg_color="transparent")
        map_grid.pack(fill="x", padx=16, pady=(8, 4))
        for col in range(3):
            map_grid.grid_columnconfigure(col, weight=1, uniform="map")

        ctk.CTkLabel(map_grid, text="Chave na base:", font=FONTS["small"], anchor="w").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        ctk.CTkLabel(map_grid, text="Atualizar coluna da base:", font=FONTS["small"], anchor="w").grid(
            row=0, column=1, sticky="w", padx=4
        )
        ctk.CTkLabel(map_grid, text="Com o valor de:", font=FONTS["small"], anchor="w").grid(
            row=0, column=2, sticky="w", padx=(8, 0)
        )

        self._key_cb = ctk.CTkComboBox(
            map_grid,
            variable=self._key_col_var,
            values=[],
            state="readonly",
            command=lambda _v: self._refresh_ready_state(),
        )
        self._key_cb.grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(2, 0))
        self._tgt_cb = ctk.CTkComboBox(
            map_grid,
            variable=self._target_col_var,
            values=[],
            state="readonly",
            command=lambda _v: self._refresh_ready_state(),
        )
        self._tgt_cb.grid(row=1, column=1, sticky="ew", padx=4, pady=(2, 0))
        self._src_cb = ctk.CTkComboBox(
            map_grid,
            variable=self._source_col_var,
            values=[],
            state="readonly",
            command=lambda _v: self._refresh_ready_state(),
        )
        self._src_cb.grid(row=1, column=2, sticky="ew", padx=(8, 0), pady=(2, 0))

        ctk.CTkLabel(
            card, text="3. Arquivo de saída", font=FONTS["body_bold"], text_color=PALETTE["text"]
        ).pack(anchor="w", padx=16, pady=(6, 2))
        out_row = ctk.CTkFrame(card, fg_color="transparent")
        out_row.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkEntry(
            out_row,
            textvariable=self._out_var,
            placeholder_text="Definido automaticamente ao escolher a base...",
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

    def _build_toolbar(self) -> None:
        bar = ctk.CTkFrame(self.body_frame, fg_color="transparent")
        bar.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 6))
        self._counts_lbl = ctk.CTkLabel(
            bar,
            text="Carregue os arquivos acima para revisar as decisões.",
            font=FONTS["body_bold"],
            text_color=PALETTE["primary"],
            anchor="w",
        )
        self._counts_lbl.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(
            bar,
            text="Desfazer última",
            width=125,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=self._undo,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            bar,
            text="Aprovar alta confiança",
            width=175,
            fg_color=PALETTE["success_fg"],
            hover_color="#14532D",
            command=self._approve_all_high,
        ).pack(side="right")

    def _build_filter_bar(self) -> None:
        fbar = ctk.CTkFrame(self.body_frame, fg_color="transparent")
        fbar.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 6))

        self._filter_var = ctk.StringVar(value="Revisão / Pend.")
        self._filter_seg = ctk.CTkSegmentedButton(
            fbar,
            values=list(_FILTER_LABELS.keys()),
            variable=self._filter_var,
            command=self._on_filter_change,
        )
        self._filter_seg.pack(side="left")

        self._search_var = ctk.StringVar()
        self._search_var.trace_add("write", lambda *_: self._schedule_search())
        ctk.CTkEntry(
            fbar,
            textvariable=self._search_var,
            placeholder_text="Buscar nome, matrícula ou regra...",
            width=210,
        ).pack(side="right")

    def _build_pager(self) -> None:
        pager = ctk.CTkFrame(self.body_frame, fg_color="transparent")
        pager.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 12))
        self._page_lbl = ctk.CTkLabel(pager, text="", font=FONTS["small"], text_color=PALETTE["text_muted"])
        self._page_lbl.pack(side="left")
        self._next_page_btn = ctk.CTkButton(
            pager,
            text="Próximo ▶",
            width=95,
            height=26,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            state="disabled",
            command=lambda: self._change_page(1),
        )
        self._next_page_btn.pack(side="right", padx=(4, 0))
        self._prev_page_btn = ctk.CTkButton(
            pager,
            text="◀ Anterior",
            width=95,
            height=26,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            state="disabled",
            command=lambda: self._change_page(-1),
        )
        self._prev_page_btn.pack(side="right")

    def _build_actions(self) -> None:
        action_row = self.build_action_bar(
            run_text="Gerar Planilha Final Corrigida",
            on_run=self._export,
            open_text="Abrir planilha gerada",
            run_width=220,
            open_width=165,
            run_initially_disabled=True,
            initial_hint="Carregue a tabela base e o relatório para continuar.",
            with_status_label=True,
            with_progress=False,
        )
        self._send_gds_btn = ctk.CTkButton(
            action_row,
            text="Abrir no Fechamento GDS →",
            width=195,
            fg_color=PALETTE["accent"],
            hover_color="#1D4ED8",
            state="disabled",
            command=self._go_gds,
        )
        self._send_gds_btn.pack(side="right", padx=(0, 10))

    def prefill_paths(self, base_path: str, reconc_path: str) -> None:
        if base_path and Path(base_path).exists():
            self._base_var.set(base_path)
            self._load_base(base_path)
        if reconc_path and Path(reconc_path).exists():
            self._reconc_var.set(reconc_path)
            self._load_reconc(reconc_path)

    def _pick_output_file(self) -> None:
        default_name = (
            Path(self._out_var.get()).name if self._out_var.get().strip() else "Base_CORRIGIDA.xlsx"
        )
        chosen = filedialog.asksaveasfilename(
            title="Salvar planilha corrigida",
            defaultextension=".xlsx",
            initialfile=default_name,
            filetypes=[("Planilha Excel", "*.xlsx")],
        )
        if chosen:
            self._out_var.set(chosen)

    def _load_base(self, path_str: str) -> None:
        try:
            self.clear_error()
            p = Path(path_str)
            cols = self._presenter.load_base(p)
            self._key_cb.configure(values=cols)
            self._tgt_cb.configure(values=cols)
            if cols and not self._key_col_var.get():
                self._key_col_var.set(cols[0])
            if len(cols) > 1 and not self._target_col_var.get():
                self._target_col_var.set(cols[-1])
            if not self._out_var.get().strip():
                self._out_var.set(str(p.with_name(f"{p.stem}_CORRIGIDA.xlsx")))
            self._refresh_ready_state()
        except Exception as exc:
            self.show_error(translate_exception(exc))

    def _load_reconc(self, path_str: str) -> None:
        try:
            self.clear_error()
            self._presenter.load_reconciliation(Path(path_str), approve_high_confidence=True)
            src_cols = self._presenter.available_source_columns()
            self._src_cb.configure(values=src_cols)
            if src_cols and not self._source_col_var.get():
                self._source_col_var.set(src_cols[0])

            rev_items, _, _ = self._presenter.filter_decisions(mode="revisao", page=1, page_size=1)
            if rev_items:
                self._filter_mode = "revisao"
                self._filter_var.set("Revisão / Pend.")
            else:
                self._filter_mode = "todos"
                self._filter_var.set("Todos")
            self._current_page = 1
            self._render_decisions()
            self._refresh_ready_state()
        except Exception as exc:
            self.show_error(translate_exception(exc))

    def _refresh_ready_state(self) -> None:
        err = self._presenter.validate_before_export(
            self._key_col_var.get(),
            self._target_col_var.get(),
            self._source_col_var.get(),
        )
        self.set_action_ready(err is None, err or "")

    def _on_filter_change(self, label: str) -> None:
        self._filter_mode = _FILTER_LABELS.get(label, "todos")
        self._current_page = 1
        self._render_decisions()

    def _schedule_search(self) -> None:
        if self._search_job is not None:
            with contextlib.suppress(tk.TclError):
                self.after_cancel(self._search_job)
        self._search_job = self.after(200, self._apply_search)

    def _apply_search(self) -> None:
        self._search_job = None
        self._current_page = 1
        self._render_decisions()

    def _change_page(self, delta: int) -> None:
        self._current_page += delta
        self._render_decisions()

    def _refresh_counts(self) -> None:
        counts = self._presenter.summary_counts()
        self._counts_lbl.configure(
            text=f"Alta conf. aprovados: {counts['alta_aprovados']}  |  "
            f"Manual aprovados: {counts['manual_aprovados']}  |  "
            f"Rejeitados: {counts['rejeitados']}  |  "
            f"Pendentes: {counts['pendentes']}"
        )

    def _update_row_in_place(self, real_idx: int) -> None:
        refs = self._row_refs.get(real_idx)
        if refs is None or not (0 <= real_idx < len(self._presenter.decisions)):
            return
        dec = self._presenter.decisions[real_idx]
        row_frame, info_lbl, btns = refs
        bg = _DECISION_ROW_COLORS.get(dec.decision, PALETTE["warning_bg"])
        row_frame.configure(bg=bg)
        info_lbl.configure(bg=bg)
        for val, btn in btns.items():
            is_sel = dec.decision == val
            btn.configure(
                bg=_DECISION_ACTIVE_BG[val] if is_sel else PALETTE["surface"],
                fg="#FFFFFF" if is_sel else PALETTE["text"],
                activebackground=_DECISION_ACTIVE_BG[val] if is_sel else PALETTE["neutral_bg"],
                activeforeground="#FFFFFF" if is_sel else PALETTE["text"],
            )

    def _render_native_row(self, real_idx: int, dec: Any) -> None:
        bg = _DECISION_ROW_COLORS.get(dec.decision, PALETTE["warning_bg"])
        row = tk.Frame(
            self._list_frame, bg=bg, bd=0, highlightthickness=1, highlightbackground=PALETTE["border"]
        )
        row.pack(fill="x", padx=10, pady=2)

        row_font = NativeFontRegistry.font("row")
        tier_tag = "ALTA" if dec.source_tier == "ALTA_CONFIANCA" else "REVISÃO"
        info = f"[{tier_tag}] {dec.target_key} — {dec.target_name}  ({dec.rule}, {dec.confidence:.0f}%)"
        info_lbl = tk.Label(row, text=info, font=row_font, bg=bg, fg=PALETTE["text"], anchor="w")
        info_lbl.pack(side="left", fill="x", expand=True, padx=10, pady=5)

        detail_btn = tk.Button(
            row,
            text="?",
            width=3,
            font=row_font,
            bg=PALETTE["neutral_bg"],
            fg=PALETTE["text"],
            relief="flat",
            cursor="hand2",
            command=functools.partial(self._open_detail, real_idx),
        )
        detail_btn.pack(side="left", padx=(2, 4), pady=4)
        Tooltip(detail_btn, "Ver detalhes comparativos: Original × Proposta")

        btns: dict[DecisionValue, tk.Button] = {}
        choices: tuple[tuple[str, DecisionValue], ...] = (
            ("Aprovar", "APROVAR"),
            ("Rejeitar", "REJEITAR"),
            ("Pendente", "PENDENTE"),
        )
        for label, val in choices:
            is_sel = dec.decision == val
            btn = tk.Button(
                row,
                text=label,
                width=8,
                font=row_font,
                bg=_DECISION_ACTIVE_BG[val] if is_sel else PALETTE["surface"],
                fg="#FFFFFF" if is_sel else PALETTE["text"],
                relief="flat",
                cursor="hand2",
                command=functools.partial(self._set_decision, real_idx, val),
            )
            btn.pack(side="left", padx=2, pady=4)
            btns[val] = btn
        self._row_refs[real_idx] = (row, info_lbl, btns)

    def _render_decisions(self) -> None:
        self._row_refs.clear()
        for child in self._list_frame.winfo_children():
            child.destroy()

        self._refresh_counts()
        if not self._presenter.decisions:
            ctk.CTkLabel(
                self._list_frame,
                text="Nenhuma decisão carregada ainda.",
                text_color=PALETTE["text_muted"],
            ).pack(padx=16, pady=12)
            self._page_lbl.configure(text="")
            self._prev_page_btn.configure(state="disabled")
            self._next_page_btn.configure(state="disabled")
            return

        query = self._search_var.get()
        all_filtered, total_filtered, _ = self._presenter.filter_decisions(
            mode=self._filter_mode, query=query, page=1, page_size=max(1, len(self._presenter.decisions))
        )
        self._ordered_filtered_indices = [idx for idx, _ in all_filtered]

        page_items, total_filtered, total_pages = self._presenter.filter_decisions(
            mode=self._filter_mode, query=query, page=self._current_page, page_size=self.PAGE_SIZE
        )
        self._current_page = max(1, min(total_pages, self._current_page))
        self._page_lbl.configure(
            text=f"Página {self._current_page} de {total_pages}  ({total_filtered} registro(s) no filtro)"
        )
        self._prev_page_btn.configure(state="normal" if self._current_page > 1 else "disabled")
        self._next_page_btn.configure(state="normal" if self._current_page < total_pages else "disabled")

        if not page_items:
            ctk.CTkLabel(
                self._list_frame,
                text="Nenhum registro corresponde ao filtro ou busca atual.",
                text_color=PALETTE["text_muted"],
            ).pack(padx=16, pady=12)
            return

        for real_idx, dec in page_items:
            self._render_native_row(real_idx, dec)

    def _detail_nav_meta(self, real_idx: int) -> tuple[str, bool, bool]:
        if real_idx not in self._ordered_filtered_indices:
            return "", False, False
        pos = self._ordered_filtered_indices.index(real_idx)
        total = len(self._ordered_filtered_indices)
        return f"Caso {pos + 1} de {total}", pos > 0, pos < total - 1

    def _open_detail(self, real_idx: int) -> None:
        try:
            detail = self._presenter.get_decision_detail(
                real_idx,
                key_column=self._key_col_var.get(),
                target_column=self._target_col_var.get(),
                source_column=self._source_col_var.get(),
            )
            pos_txt, has_prev, has_next = self._detail_nav_meta(real_idx)
            DecisionDetailDialog(
                self,
                detail,
                on_decide=self._decide_from_dialog,
                on_navigate=self._navigate_detail,
                position_text=pos_txt,
                has_prev=has_prev,
                has_next=has_next,
            )
        except Exception as exc:
            self.show_error(translate_exception(exc))

    def _navigate_detail(
        self, current_index: int, delta: int
    ) -> tuple[DecisionDetail, str, bool, bool] | None:
        next_idx = self._presenter.next_index_in_order(current_index, self._ordered_filtered_indices, delta)
        if next_idx is None:
            return None
        detail = self._presenter.get_decision_detail(
            next_idx,
            key_column=self._key_col_var.get(),
            target_column=self._target_col_var.get(),
            source_column=self._source_col_var.get(),
        )
        pos_txt, has_prev, has_next = self._detail_nav_meta(next_idx)
        return detail, pos_txt, has_prev, has_next

    def _decide_from_dialog(self, real_idx: int, value: Any) -> str | None:
        self.clear_error()
        err_msg = self._presenter.set_decision(real_idx, value)
        if err_msg:
            return err_msg
        self._update_row_in_place(real_idx)
        self._refresh_counts()
        return None

    def _set_decision(self, real_idx: int, value: Any) -> None:
        self.clear_error()
        err_msg = self._presenter.set_decision(real_idx, value)
        if err_msg:
            self.show_error(
                FriendlyError(
                    what_happened=err_msg,
                    how_to_fix="Cada registro da base pode receber apenas um candidato aprovado.",
                )
            )
            return
        self._update_row_in_place(real_idx)
        self._refresh_counts()

    def _approve_all_high(self) -> None:
        self._presenter.set_all_high_confidence(True)
        self._render_decisions()

    def _undo(self) -> None:
        if self._presenter.undo_last_decision():
            self._render_decisions()

    def _go_gds(self) -> None:
        if self._on_send_to_gds and self._last_output:
            self._on_send_to_gds(self._last_output)

    def _export(self) -> None:
        self.clear_error()
        try:
            err = self._presenter.validate_before_export(
                self._key_col_var.get(),
                self._target_col_var.get(),
                self._source_col_var.get(),
            )
            if err is not None:
                raise ValueError(err)
            base_path = self._presenter.base_path
            if base_path is None:
                raise ValueError("Carregue a tabela base antes de exportar.")
            out_str = self._out_var.get().strip()
            target_out = Path(out_str) if out_str else base_path.with_name(f"{base_path.stem}_CORRIGIDA.xlsx")
            updates = [
                FieldUpdateSpec(
                    target_column=self._target_col_var.get(),
                    source_column=self._source_col_var.get(),
                )
            ]
            result, saved = self._presenter.apply_and_export(
                key_column=self._key_col_var.get(),
                field_updates=updates,
                output_path=target_out,
            )
            self._last_output = str(saved)
            if self._open_btn is not None:
                self._open_btn.configure(state="normal")
            self._send_gds_btn.configure(state="normal")
            if self._status_lbl is not None:
                self._status_lbl.configure(
                    text=f"Salvo! {result.stats['registros_atualizados']} registro(s) atualizado(s)."
                )
        except Exception as exc:
            self.show_error(translate_exception(exc))
