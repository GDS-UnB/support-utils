"""Pop-up comparativo Original x Proposta para inspecao de casos na tela de Aprovacao."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from support_utils.hub.presenters import DecisionDetail
from support_utils.hub.theme import FONTS, PALETTE
from support_utils.reconciler import DecisionValue


class DecisionDetailDialog(ctk.CTkToplevel):
    """Exibe lado a lado os dados da Base Principal vs Base Candidata e acoes rapidas."""

    def __init__(
        self,
        master: Any,
        detail: DecisionDetail,
        on_decide: Callable[[int, DecisionValue], str | None],
    ) -> None:
        super().__init__(master)
        self._detail = detail
        self._on_decide = on_decide

        self.title("Detalhes da Reconciliacao — Original x Proposta")
        self.geometry("760x620")
        self.minsize(640, 480)
        self.configure(fg_color=PALETTE["bg"])
        self.transient(master)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())

        self._build_header(detail)
        self._build_comparison_card(detail)
        self._build_update_preview_card(detail)
        self._build_extra_fields_card(detail)

        self._err_lbl = ctk.CTkLabel(
            self, text="", font=FONTS["small"], text_color=PALETTE["error_fg"], wraplength=700, anchor="w"
        )
        self._err_lbl.pack(fill="x", padx=18, pady=(0, 4))

        self._build_footer(detail)

    def _build_header(self, detail: DecisionDetail) -> None:
        card = ctk.CTkFrame(
            self,
            fg_color=PALETTE["surface"],
            border_color=PALETTE["border"],
            border_width=1,
            corner_radius=10,
        )
        card.pack(fill="x", padx=18, pady=(16, 10))

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 4))

        is_high = detail.source_tier == "ALTA_CONFIANCA"
        badge_bg = PALETTE["success_bg"] if is_high else PALETTE["warning_bg"]
        badge_fg = PALETTE["success_fg"] if is_high else PALETTE["warning_fg"]
        badge_txt = "ALTA CONFIANCA" if is_high else "REVISAO MANUAL"
        ctk.CTkLabel(
            top,
            text=f" {badge_txt} ",
            font=FONTS["small"],
            fg_color=badge_bg,
            text_color=badge_fg,
            corner_radius=6,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkLabel(
            top,
            text=f"Regra: {detail.rule or '—'}   |   Confianca: {detail.confidence:.0f}%   |   Status atual: {detail.decision}",
            font=FONTS["body_bold"],
            text_color=PALETTE["text"],
        ).pack(side="left")

        if detail.explanation:
            ctk.CTkLabel(
                card,
                text=detail.explanation,
                font=FONTS["small"],
                text_color=PALETTE["text_muted"],
                wraplength=690,
                justify="left",
                anchor="w",
            ).pack(fill="x", padx=14, pady=(2, 8))

        if detail.divergence_type or detail.extra_records_note:
            notes: list[str] = []
            if detail.divergence_type:
                notes.append(f"Divergencia de ID: {detail.divergence_type}")
            if detail.extra_records_note:
                notes.append(f"Outros registros: {detail.extra_records_note}")
            ctk.CTkLabel(
                card,
                text="  |  ".join(notes),
                font=FONTS["small"],
                text_color=PALETTE["warning_fg"],
                wraplength=690,
                justify="left",
                anchor="w",
            ).pack(fill="x", padx=14, pady=(0, 10))

    def _build_comparison_card(self, detail: DecisionDetail) -> None:
        card = ctk.CTkFrame(
            self,
            fg_color=PALETTE["surface"],
            border_color=PALETTE["border"],
            border_width=1,
            corner_radius=10,
        )
        card.pack(fill="x", padx=18, pady=(0, 10))

        ctk.CTkLabel(
            card,
            text="Comparacao lado a lado (campos divergentes destacados em amarelo)",
            font=FONTS["body_bold"],
            text_color=PALETTE["primary"],
            anchor="w",
        ).pack(fill="x", padx=14, pady=(10, 6))

        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="x", padx=14, pady=(0, 12))
        grid.grid_columnconfigure(1, weight=1)
        grid.grid_columnconfigure(2, weight=1)

        ctk.CTkLabel(grid, text="Campo", font=FONTS["small"], text_color=PALETTE["text_muted"]).grid(
            row=0, column=0, sticky="w", padx=(0, 10), pady=2
        )
        ctk.CTkLabel(
            grid, text="Original (Base Principal)", font=FONTS["body_bold"], text_color=PALETTE["text"]
        ).grid(row=0, column=1, sticky="w", padx=6, pady=2)
        ctk.CTkLabel(
            grid, text="Proposta (Base Candidata)", font=FONTS["body_bold"], text_color=PALETTE["text"]
        ).grid(row=0, column=2, sticky="w", padx=6, pady=2)

        rows = [
            ("Identificador", detail.original_id, detail.proposed_id, detail.id_differs),
            ("Nome", detail.original_name, detail.proposed_name, detail.name_differs),
            ("E-mail", detail.original_email, detail.proposed_email, detail.email_differs),
        ]
        for r_idx, (label, orig, prop, differs) in enumerate(rows, start=1):
            bg = PALETTE["warning_bg"] if differs else PALETTE["bg"]
            ctk.CTkLabel(grid, text=label, font=FONTS["body_bold"], width=95, anchor="w").grid(
                row=r_idx, column=0, sticky="w", padx=(0, 10), pady=3
            )
            ctk.CTkLabel(
                grid,
                text=orig or "—",
                font=FONTS["small"],
                fg_color=bg,
                corner_radius=6,
                anchor="w",
                padx=8,
                pady=5,
            ).grid(row=r_idx, column=1, sticky="ew", padx=4, pady=3)
            ctk.CTkLabel(
                grid,
                text=prop or "—",
                font=FONTS["small"],
                fg_color=bg,
                corner_radius=6,
                anchor="w",
                padx=8,
                pady=5,
            ).grid(row=r_idx, column=2, sticky="ew", padx=4, pady=3)

    def _build_update_preview_card(self, detail: DecisionDetail) -> None:
        card = ctk.CTkFrame(
            self,
            fg_color=PALETTE["surface"],
            border_color=PALETTE["border"],
            border_width=1,
            corner_radius=10,
        )
        card.pack(fill="x", padx=18, pady=(0, 10))
        ctk.CTkLabel(
            card,
            text="Impacto na Tabela Base",
            font=FONTS["body_bold"],
            text_color=PALETTE["primary"],
            anchor="w",
        ).pack(fill="x", padx=14, pady=(10, 4))

        if detail.update_preview is not None:
            col_name, old_val, new_val = detail.update_preview
            txt = f"Coluna '{col_name}':   {old_val or '(vazio)'}   →   {new_val or '(vazio)'}"
            color = PALETTE["success_fg"] if old_val != new_val else PALETTE["text_muted"]
        elif not detail.base_row_found:
            txt = "Registro nao localizado na Tabela Base com a chave atual selecionada (ou base nao carregada)."
            color = PALETTE["warning_fg"]
        else:
            txt = "Selecione as colunas 'Atualizar coluna da base' e 'Com o valor de' para visualizar o impacto."
            color = PALETTE["text_muted"]

        ctk.CTkLabel(card, text=txt, font=FONTS["body"], text_color=color, anchor="w", wraplength=690).pack(
            fill="x", padx=14, pady=(0, 12)
        )

    def _build_extra_fields_card(self, detail: DecisionDetail) -> None:
        card = ctk.CTkFrame(
            self,
            fg_color=PALETTE["surface"],
            border_color=PALETTE["border"],
            border_width=1,
            corner_radius=10,
        )
        card.pack(fill="both", expand=True, padx=18, pady=(0, 8))
        ctk.CTkLabel(
            card,
            text="Demais informacoes do registro",
            font=FONTS["body_bold"],
            text_color=PALETTE["primary"],
            anchor="w",
        ).pack(fill="x", padx=14, pady=(10, 4))

        box = ctk.CTkTextbox(card, font=FONTS["mono"], fg_color=PALETTE["bg"])
        box.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        if detail.extra_fields:
            lines = [f"{k}: {v}" for k, v in detail.extra_fields]
            box.insert("1.0", "\n".join(lines))
        else:
            box.insert("1.0", "Nenhum campo adicional disponivel neste registro.")
        box.configure(state="disabled")

    def _build_footer(self, detail: DecisionDetail) -> None:
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=18, pady=(4, 16))

        ctk.CTkButton(
            foot,
            text="Fechar",
            width=95,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))

        for label, val, bg in [
            ("Pendente", "PENDENTE", PALETTE["warning_fg"]),
            ("Rejeitar", "REJEITAR", PALETTE["error_fg"]),
            ("Aprovar", "APROVAR", PALETTE["success_fg"]),
        ]:
            is_current = detail.decision == val
            ctk.CTkButton(
                foot,
                text=f"✓ {label}" if is_current else label,
                width=110,
                fg_color=bg if is_current else PALETTE["primary"],
                command=lambda v=val: self._apply_choice(v),
            ).pack(side="left", padx=(0, 8))

    def _apply_choice(self, value: DecisionValue) -> None:
        err_msg = self._on_decide(self._detail.index, value)
        if err_msg:
            self._err_lbl.configure(text=err_msg)
            return
        self.destroy()
