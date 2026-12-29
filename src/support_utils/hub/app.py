"""Janela principal do Hub Gráfico Unificado (lazy tabs, System-DPI multiplataforma e status)."""

from __future__ import annotations

import argparse
import contextlib
import multiprocessing
import os
import sys
from collections.abc import Callable
from tkinter import messagebox
from typing import Any

import customtkinter as ctk

from support_utils.hub.presenters import parse_ui_scale_env
from support_utils.hub.theme import FONTS, PALETTE
from support_utils.hub.views import (
    ApprovalView,
    GdsView,
    HomeView,
    PdfView,
    ReconcileView,
    UnionView,
)


def _configure_dpi_and_scaling() -> None:
    """Usa System-DPI no Windows (delegando ao DWM/GPU) e respeita SUPPORT_UTILS_SCALE."""
    ctk.deactivate_automatic_dpi_awareness()
    if sys.platform.startswith("win"):
        import ctypes

        with contextlib.suppress(Exception):
            windll = getattr(ctypes, "windll", None)
            if windll is not None:
                windll.shcore.SetProcessDpiAwareness(1)

    custom_scale = parse_ui_scale_env(os.environ.get("SUPPORT_UTILS_SCALE"))
    if custom_scale is not None:
        ctk.set_widget_scaling(custom_scale)
        ctk.set_window_scaling(custom_scale)


class SupportHubApp(ctk.CTk):
    """Aplicação gráfica principal unificando todas as ferramentas do support-utils."""

    NAV_ITEMS: tuple[tuple[str, str, str], ...] = (
        ("geral", "home", "Início"),
        ("geral", "pdf", "PDF para Planilha"),
        ("geral", "union", "Juntar Planilhas"),
        ("geral", "reconciliar", "Cruzar e Corrigir"),
        ("geral", "aprovar", "Aprovar e Gerar Base"),
        ("gds", "gds", "Fechamento de Notas"),
    )

    def __init__(self, initial_tab: str = "home") -> None:
        _configure_dpi_and_scaling()
        super().__init__()
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        self.title("Central de Suporte — Guardiões da Saúde (UnB)")
        self.geometry("1120x740")
        self.minsize(960, 620)
        self.configure(fg_color=PALETTE["bg"])
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        self._nav_labels: dict[str, str] = {key: label for _, key, label in self.NAV_ITEMS}
        self._running_tabs: set[str] = set()
        self._views: dict[str, Any] = {}
        self._build_sidebar()

        self._content = ctk.CTkFrame(self, fg_color=PALETTE["bg"], corner_radius=0)
        self._content.grid(row=0, column=1, sticky="nsew")
        self._content.grid_rowconfigure(0, weight=1)
        self._content.grid_columnconfigure(0, weight=1)

        self._view_factories: dict[str, Callable[[], Any]] = {
            "home": lambda: HomeView(self._content, navigate=self.show_tab),
            "pdf": lambda: PdfView(
                self._content,
                on_running_change=lambda r: self._set_tab_running("pdf", r),
            ),
            "union": lambda: UnionView(
                self._content,
                on_running_change=lambda r: self._set_tab_running("union", r),
            ),
            "reconciliar": lambda: ReconcileView(
                self._content,
                on_send_to_approval=self._send_to_approval,
                on_running_change=lambda r: self._set_tab_running("reconciliar", r),
            ),
            "aprovar": lambda: ApprovalView(
                self._content,
                on_send_to_gds=self._send_to_gds,
                on_running_change=lambda r: self._set_tab_running("aprovar", r),
            ),
            "gds": lambda: GdsView(
                self._content,
                on_running_change=lambda r: self._set_tab_running("gds", r),
            ),
        }

        self._build_status_bar()
        self.show_tab(initial_tab if initial_tab in self._view_factories else "home")

    def _build_sidebar(self) -> None:
        sidebar = ctk.CTkFrame(self, width=230, fg_color=PALETTE["sidebar_bg"], corner_radius=0)
        sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        sidebar.grid_propagate(False)

        ctk.CTkLabel(
            sidebar,
            text="Guardiões da Saúde",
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
        self._status_bar_lbl = ctk.CTkLabel(
            bar,
            text="● Ambiente pronto  |  Seus arquivos originais nunca são sobrescritos",
            font=FONTS["small"],
            text_color=PALETTE["text_muted"],
            anchor="w",
        )
        self._status_bar_lbl.pack(side="left", padx=14, pady=2)

    def _ensure_view(self, tab_key: str) -> Any:
        if tab_key not in self._views:
            self._views[tab_key] = self._view_factories[tab_key]()
        return self._views[tab_key]

    def _set_tab_running(self, tab_key: str, running: bool) -> None:
        if running:
            self._running_tabs.add(tab_key)
        else:
            self._running_tabs.discard(tab_key)

        btn = self._nav_buttons.get(tab_key)
        if btn is not None:
            base = self._nav_labels[tab_key]
            btn.configure(text=f"● {base}" if running else base)

        if self._running_tabs:
            active = ", ".join(self._nav_labels[k] for k in sorted(self._running_tabs))
            self._status_bar_lbl.configure(
                text=f"● Processando em segundo plano: {active}",
                text_color=PALETTE["accent"],
            )
        else:
            self._status_bar_lbl.configure(
                text="● Ambiente pronto  |  Seus arquivos originais nunca são sobrescritos",
                text_color=PALETTE["text_muted"],
            )

    def show_tab(self, tab_key: str) -> None:
        target = self._ensure_view(tab_key)
        for key, view in self._views.items():
            if key == tab_key:
                view.grid(row=0, column=0, sticky="nsew")
            else:
                view.grid_forget()
        for key, btn in self._nav_buttons.items():
            btn.configure(fg_color=PALETTE["sidebar_active"] if key == tab_key else "transparent")
        _ = target

    def _send_to_approval(self, base_path: str, reconc_path: str) -> None:
        approval_view: ApprovalView = self._ensure_view("aprovar")
        approval_view.prefill_paths(base_path, reconc_path)
        self.show_tab("aprovar")

    def _send_to_gds(self, file_path: str) -> None:
        gds_view: GdsView = self._ensure_view("gds")
        gds_view.prefill_file(file_path)
        self.show_tab("gds")

    def _on_close(self) -> None:
        if self._running_tabs:
            active = ", ".join(self._nav_labels[k] for k in sorted(self._running_tabs))
            confirmed = messagebox.askyesno(
                "Operação em andamento",
                f"Ainda há processamento ativo em: {active}.\n\n"
                "Deseja encerrar a janela mesmo assim?",
                parent=self,
            )
            if not confirmed:
                return
        for view in self._views.values():
            if hasattr(view, "cleanup_runner"):
                view.cleanup_runner()
        self.destroy()


def main(argv: list[str] | None = None) -> int:
    multiprocessing.freeze_support()
    parser = argparse.ArgumentParser(description="Hub Gráfico Unificado do support-utils.")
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
