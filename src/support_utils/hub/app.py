"""Janela principal do Hub Gráfico Unificado (Per-Monitor DPI v2, lazy tabs e zoom)."""

from __future__ import annotations

import argparse
import contextlib
import math
import multiprocessing
import os
import sys
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox
from typing import Any

import customtkinter as ctk
from customtkinter.windows.widgets.scaling.scaling_base_class import CTkScalingBaseClass

from support_utils.hub.dpi import (
    apply_selective_ctk_scaling,
    enable_per_monitor_dpi_awareness,
    get_monitor_work_area,
    get_system_dpi,
    get_window_dpi,
    set_initial_ctk_scaling,
)
from support_utils.hub.presenters import (
    ZOOM_PRESETS,
    clamp_window_geometry,
    compute_effective_scale,
    nearest_zoom_label,
    parse_ui_scale_env,
    parse_zoom_label,
)
from support_utils.hub.theme import FONTS, PALETTE, NativeFontRegistry
from support_utils.hub.views import (
    ApprovalView,
    GdsView,
    HomeView,
    PdfView,
    ReconcileView,
    UnionView,
)


class SupportHubApp(ctk.CTk):
    """Aplicação gráfica principal unificando todas as ferramentas do support-utils."""

    _DPI_DEBOUNCE_MS = 350

    NAV_ITEMS: tuple[tuple[str, str, str], ...] = (
        ("geral", "home", "Início"),
        ("geral", "pdf", "PDF para Planilha"),
        ("geral", "union", "Juntar Planilhas"),
        ("geral", "reconciliar", "Cruzar e Corrigir"),
        ("geral", "aprovar", "Aprovar e Gerar Base"),
        ("gds", "gds", "Fechamento de Notas"),
    )

    def __init__(self, initial_tab: str = "home") -> None:
        enable_per_monitor_dpi_awareness()
        self._monitor_dpi = get_system_dpi()
        env_scale = parse_ui_scale_env(os.environ.get("SUPPORT_UTILS_SCALE"))
        self._user_zoom = 1.0 if env_scale is None else env_scale
        self._effective_scale = compute_effective_scale(self._monitor_dpi, self._user_zoom)
        set_initial_ctk_scaling(self._effective_scale)

        super().__init__()
        NativeFontRegistry.init_for_root(self, self._effective_scale)
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        self.title("Central de Suporte — Guardiões da Saúde (UnB)")
        self.geometry("1120x680")
        self.minsize(880, 560)
        self.configure(fg_color=PALETTE["bg"])
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._dpi_debounce_job: str | None = None
        self._active_tab: str = ""
        self._view_scales: dict[str, float] = {}

        if sys.platform.startswith("win"):
            self.bind("<Configure>", self._schedule_dpi_check, add="+")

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

    def block_update_dimensions_event(self) -> None:
        """Corrige bug do CustomTkinter 6.0.0 que mantinha o flag em False."""
        self._block_update_dimensions_event = True

    def _set_scaling(self, new_widget_scaling: float, new_window_scaling: float) -> None:
        """Reescala janela sem flash de opacidade, sem trava de 1s e preservando 'zoomed'."""
        CTkScalingBaseClass._set_scaling(self, new_widget_scaling, new_window_scaling)
        self._set_scaled_min_max()
        if self.state() == "zoomed":
            return

        target_w = self._apply_window_scaling(self._current_width)
        target_h = self._apply_window_scaling(self._current_height)
        work_w, work_h = get_monitor_work_area(
            self.winfo_id(),
            self.winfo_screenwidth(),
            self.winfo_screenheight(),
        )
        clamped_w, clamped_h = clamp_window_geometry(target_w, target_h, work_w, work_h)
        self.block_update_dimensions_event()
        tk.Tk.geometry(self, f"{clamped_w}x{clamped_h}")
        self.after_idle(self.unblock_update_dimensions_event)

    def _schedule_dpi_check(self, _event: Any = None) -> None:
        if self._dpi_debounce_job is not None:
            with contextlib.suppress(tk.TclError):
                self.after_cancel(self._dpi_debounce_job)
        self._dpi_debounce_job = self.after(self._DPI_DEBOUNCE_MS, self._sync_monitor_dpi)

    def _sync_monitor_dpi(self) -> None:
        self._dpi_debounce_job = None
        if not self.winfo_exists():
            return
        new_dpi = get_window_dpi(self.winfo_id())
        if math.isclose(new_dpi, self._monitor_dpi, abs_tol=0.5):
            return
        self._monitor_dpi = new_dpi
        self._apply_effective_scale(compute_effective_scale(self._monitor_dpi, self._user_zoom))

    def _apply_effective_scale(self, new_scale: float) -> None:
        if math.isclose(new_scale, self._effective_scale, abs_tol=1e-3):
            return
        self._effective_scale = new_scale
        NativeFontRegistry.update_scale(new_scale)
        hidden_views = {view for key, view in self._views.items() if key != self._active_tab}
        apply_selective_ctk_scaling(self, new_scale, skip_roots=hidden_views)
        if self._active_tab in self._views:
            self._view_scales[self._active_tab] = new_scale

    def _on_zoom_change(self, label: str) -> None:
        self._user_zoom = parse_zoom_label(label)
        self._apply_effective_scale(compute_effective_scale(self._monitor_dpi, self._user_zoom))

    def _build_sidebar(self) -> None:
        sidebar = ctk.CTkFrame(self, width=240, fg_color=PALETTE["sidebar_bg"], corner_radius=0)
        sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        sidebar.grid_propagate(False)

        ctk.CTkLabel(
            sidebar,
            text="Guardiões da Saúde",
            font=FONTS["sidebar_brand"],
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
                    font=FONTS["sidebar_group"],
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
            height=30,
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
        self._status_bar_lbl.pack(side="left", padx=14, pady=3)

        zoom_box = ctk.CTkFrame(bar, fg_color="transparent")
        zoom_box.pack(side="right", padx=(6, 12), pady=2)
        ctk.CTkLabel(
            zoom_box,
            text="Zoom:",
            font=FONTS["small"],
            text_color=PALETTE["text_muted"],
        ).pack(side="left", padx=(0, 6))
        self._zoom_var = ctk.StringVar(value=nearest_zoom_label(self._user_zoom))
        self._zoom_menu = ctk.CTkOptionMenu(
            zoom_box,
            variable=self._zoom_var,
            values=[lbl for lbl, _ in ZOOM_PRESETS],
            width=78,
            height=22,
            font=FONTS["small"],
            dropdown_font=FONTS["small"],
            fg_color=PALETTE["neutral_bg"],
            button_color=PALETTE["border"],
            button_hover_color=PALETTE["border"],
            text_color=PALETTE["text"],
            command=self._on_zoom_change,
        )
        self._zoom_menu.pack(side="left")

    def _ensure_view(self, tab_key: str) -> Any:
        if tab_key not in self._views:
            self._views[tab_key] = self._view_factories[tab_key]()
            self._view_scales[tab_key] = self._effective_scale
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
        self._active_tab = tab_key
        view_scale = self._view_scales.get(tab_key, self._effective_scale)
        if not math.isclose(view_scale, self._effective_scale, abs_tol=1e-3):
            apply_selective_ctk_scaling(self, self._effective_scale, only_root=target)
            self._view_scales[tab_key] = self._effective_scale
        for key, view in self._views.items():
            if key == tab_key:
                view.grid(row=0, column=0, sticky="nsew")
            else:
                view.grid_forget()
        for key, btn in self._nav_buttons.items():
            btn.configure(fg_color=PALETTE["sidebar_active"] if key == tab_key else "transparent")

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
                f"Ainda há processamento ativo em: {active}.\n\nDeseja encerrar a janela mesmo assim?",
                parent=self,
            )
            if not confirmed:
                return
        if self._dpi_debounce_job is not None:
            with contextlib.suppress(tk.TclError):
                self.after_cancel(self._dpi_debounce_job)
            self._dpi_debounce_job = None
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
