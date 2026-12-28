"""Janela principal do Hub Grafico Unificado (navegacao lateral minimalista)."""

from __future__ import annotations

import argparse
import multiprocessing
from typing import Any

import customtkinter as ctk

from support_utils.hub.theme import FONTS, PALETTE
from support_utils.hub.views import (
    ApprovalView,
    GdsView,
    HomeView,
    PdfView,
    ReconcileView,
    UnionView,
)


class SupportHubApp(ctk.CTk):
    """Aplicacao grafica principal unificando todas as ferramentas do support-utils."""

    NAV_ITEMS: tuple[tuple[str, str, str], ...] = (
        ("geral", "home", "Inicio"),
        ("geral", "pdf", "PDF para Planilha"),
        ("geral", "union", "Juntar Planilhas (UNION)"),
        ("geral", "reconciliar", "Cruzar e Corrigir"),
        ("geral", "aprovar", "Aprovar e Gerar Base"),
        ("gds", "gds", "Fechamento de Notas"),
    )

    def __init__(self, initial_tab: str = "home") -> None:
        super().__init__()
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        self.title("Central de Suporte — Guardioes da Saude (UnB)")
        self.geometry("1120x740")
        self.minsize(960, 620)
        self.configure(fg_color=PALETTE["bg"])

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        self._views: dict[str, Any] = {}
        self._build_sidebar()

        self._content = ctk.CTkFrame(self, fg_color=PALETTE["bg"], corner_radius=0)
        self._content.grid(row=0, column=1, sticky="nsew")
        self._content.grid_rowconfigure(0, weight=1)
        self._content.grid_columnconfigure(0, weight=1)

        self._views["home"] = HomeView(self._content, navigate=self.show_tab)
        self._views["pdf"] = PdfView(self._content)
        self._views["union"] = UnionView(self._content)
        self._views["reconciliar"] = ReconcileView(self._content, on_send_to_approval=self._send_to_approval)
        self._views["aprovar"] = ApprovalView(self._content)
        self._views["gds"] = GdsView(self._content)

        self._build_status_bar()
        self.show_tab(initial_tab if initial_tab in self._views else "home")

    def _build_sidebar(self) -> None:
        sidebar = ctk.CTkFrame(self, width=230, fg_color=PALETTE["sidebar_bg"], corner_radius=0)
        sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        sidebar.grid_propagate(False)

        ctk.CTkLabel(
            sidebar,
            text="Guardioes da Saude",
            font=("Segoe UI", 14, "bold"),
            text_color="#FFFFFF",
            anchor="w",
        ).pack(fill="x", padx=18, pady=(22, 2))
        ctk.CTkLabel(
            sidebar,
            text="Central de Ferramentas",
            font=FONTS["small"],
            text_color=PALETTE["sidebar_muted"],
            anchor="w",
        ).pack(fill="x", padx=18, pady=(0, 20))

        last_group = ""
        for group, key, label in self.NAV_ITEMS:
            if group != last_group:
                group_title = "FERRAMENTAS GERAIS" if group == "geral" else "DISCIPLINA GDS (UnB)"
                ctk.CTkLabel(
                    sidebar,
                    text=group_title,
                    font=("Segoe UI", 8, "bold"),
                    text_color=PALETTE["sidebar_muted"],
                    anchor="w",
                ).pack(fill="x", padx=18, pady=(12, 4))
                last_group = group

            btn = ctk.CTkButton(
                sidebar,
                text=label,
                anchor="w",
                height=36,
                corner_radius=8,
                fg_color="transparent",
                hover_color=PALETTE["sidebar_hover"],
                text_color=PALETTE["sidebar_text"],
                font=FONTS["body"],
                command=lambda k=key: self.show_tab(k),
            )
            btn.pack(fill="x", padx=10, pady=2)
            self._nav_buttons[key] = btn

    def _build_status_bar(self) -> None:
        bar = ctk.CTkFrame(
            self,
            height=26,
            fg_color=PALETTE["surface"],
            border_color=PALETTE["border"],
            border_width=1,
            corner_radius=0,
        )
        bar.grid(row=1, column=1, sticky="ew")
        ctk.CTkLabel(
            bar,
            text="● Ambiente pronto  |  Seus arquivos originais nunca sao sobrescritos",
            font=FONTS["small"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        ).pack(side="left", padx=14, pady=2)

    def show_tab(self, tab_key: str) -> None:
        for key, view in self._views.items():
            if key == tab_key:
                view.grid(row=0, column=0, sticky="nsew")
            else:
                view.grid_forget()
        for key, btn in self._nav_buttons.items():
            btn.configure(fg_color=PALETTE["sidebar_active"] if key == tab_key else "transparent")

    def _send_to_approval(self, base_path: str, reconc_path: str) -> None:
        approval_view: ApprovalView = self._views["aprovar"]
        approval_view.prefill_paths(base_path, reconc_path)
        self.show_tab("aprovar")


def main(argv: list[str] | None = None) -> int:
    multiprocessing.freeze_support()
    parser = argparse.ArgumentParser(description="Hub Grafico Unificado do support-utils.")
    parser.add_argument(
        "--aba",
        type=str,
        default="home",
        choices=["home", "pdf", "union", "reconciliar", "aprovar", "gds"],
        help="Aba inicial do Hub.",
    )
    args = parser.parse_args(argv)
    app = SupportHubApp(initial_tab=args.aba)
    app.mainloop()
    return 0
