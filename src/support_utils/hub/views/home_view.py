"""Tela inicial com guia rapido 'Qual ferramenta devo usar?' e atalhos independentes."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from support_utils.hub.components import HelpDialog
from support_utils.hub.theme import FONTS, PALETTE, SPACING


class HomeView(ctk.CTkScrollableFrame):
    """Apresenta de forma minimalista para que serve cada ferramenta do repositorio."""

    def __init__(self, master: Any, navigate: Callable[[str], None]) -> None:
        super().__init__(master, fg_color=PALETTE["bg"])
        self._navigate = navigate

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=SPACING["page_pad"], pady=(SPACING["page_pad"], 8))
        ctk.CTkLabel(
            header,
            text="Central de Suporte — Guardioes da Saude",
            font=FONTS["title"],
            text_color=PALETTE["text"],
            anchor="w",
        ).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(
            header,
            text="? Ajuda",
            command=self._show_help,
            width=84,
            fg_color=PALETTE["neutral_bg"],
            text_color=PALETTE["text"],
            hover_color="#CBD5E1",
        ).pack(side="right")

        ctk.CTkLabel(
            self,
            text="Escolha abaixo o que voce precisa fazer hoje. Cada ferramenta funciona de forma independente.",
            font=FONTS["subtitle"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        ).pack(fill="x", padx=SPACING["page_pad"], pady=(0, 18))

        ctk.CTkLabel(
            self,
            text="Ferramentas Gerais",
            font=FONTS["section"],
            text_color=PALETTE["primary"],
            anchor="w",
        ).pack(fill="x", padx=SPACING["page_pad"], pady=(0, 8))

        grid_general = ctk.CTkFrame(self, fg_color="transparent")
        grid_general.pack(fill="x", padx=SPACING["page_pad"], pady=(0, 18))
        for col in range(2):
            grid_general.grid_columnconfigure(col, weight=1)

        general_cards = [
            (
                "pdf",
                "PDF para Planilha",
                "Transforme listas de presenca ou tabelas em PDF em planilhas CSV/Excel sem quebrar acentos.",
                "Abrir Conversor",
            ),
            (
                "union",
                "Juntar Planilhas (UNION)",
                "Empilhe varios arquivos CSV/XLSX (estilo PowerBI), escolhendo quais colunas unir e seus nomes finais.",
                "Abrir Unificador",
            ),
            (
                "reconciliar",
                "Cruzar e Corrigir Planilhas",
                "Concilie duas bases quando matricula ou CPF estiver errado, faltando ou trocado (com auditoria).",
                "Abrir Reconciliador",
            ),
            (
                "aprovar",
                "Aprovar e Gerar Base Corrigida",
                "Aprove os casos de alta confianca, revise os ambiguos e gere a tabela base pronta para envio.",
                "Abrir Aprovacao",
            ),
        ]
        for idx, (tab, title, desc, cta) in enumerate(general_cards):
            self._build_card(grid_general, title, desc, cta, tab).grid(
                row=idx // 2,
                column=idx % 2,
                sticky="nsew",
                padx=6,
                pady=6,
            )

        ctk.CTkLabel(
            self,
            text="Disciplina GDS (UnB) — Recursos Independentes",
            font=FONTS["section"],
            text_color=PALETTE["primary"],
            anchor="w",
        ).pack(fill="x", padx=SPACING["page_pad"], pady=(4, 8))

        self._build_card(
            self,
            "Fechamento de Notas, Mencoes UnB e Arredondamento",
            "Converta notas da escala 0-100 para 0-10, aplique mencoes oficiais UnB (SS/MS/MM/MI/II/SR) "
            "e arredonde ate X decimos apenas quando mudar de mencao (com frequencia >= 75%).",
            "Abrir Fechamento GDS",
            "gds",
        ).pack(fill="x", padx=SPACING["page_pad"] + 6, pady=(0, 24))

    def _build_card(self, parent: Any, title: str, desc: str, cta: str, tab: str) -> ctk.CTkFrame:
        card = ctk.CTkFrame(
            parent,
            fg_color=PALETTE["surface"],
            border_color=PALETTE["border"],
            border_width=1,
            corner_radius=12,
        )
        ctk.CTkLabel(
            card,
            text=title,
            font=FONTS["body_bold"],
            text_color=PALETTE["text"],
            anchor="w",
        ).pack(fill="x", padx=16, pady=(14, 4))
        ctk.CTkLabel(
            card,
            text=desc,
            font=FONTS["small"],
            text_color=PALETTE["text_muted"],
            anchor="w",
            wraplength=360,
            justify="left",
        ).pack(fill="x", padx=16, pady=(0, 12))
        ctk.CTkButton(
            card,
            text=cta,
            command=lambda t=tab: self._navigate(t),
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            width=160,
        ).pack(anchor="w", padx=16, pady=(0, 14))
        return card

    def _show_help(self) -> None:
        HelpDialog(
            self,
            "Qual ferramenta devo usar?",
            "• Recebeu uma lista em PDF?\n"
            "  Use 'PDF para Planilha'.\n\n"
            "• Tem varios arquivos de eventos e quer juntar um embaixo do outro (ex: para PowerBI)?\n"
            "  Use 'Juntar Planilhas (UNION)'.\n\n"
            "• Precisa encontrar a mesma pessoa em duas planilhas quando a matricula esta errada?\n"
            "  Use 'Cruzar e Corrigir Planilhas' e depois 'Aprovar e Gerar Base Corrigida'.\n\n"
            "• Precisa ajustar escala (0-100 -> 0-10), mencoes UnB e arredondar decimos perto de subir de mencao?\n"
            "  Use 'Fechamento de Notas (GDS)' — ele funciona sozinho, sem precisar das etapas anteriores.\n\n"
            "Dica: nenhuma ferramenta altera seus arquivos originais. Sempre criamos um novo arquivo de saida.",
        )
