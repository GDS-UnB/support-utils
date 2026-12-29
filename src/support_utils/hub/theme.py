"""Design tokens minimalistas e acessíveis (WCAG AA) + registro de fontes nativas."""

from __future__ import annotations

import contextlib
from typing import Any, Literal

from support_utils.hub.presenters.base import scaled_pixel_font_size

PALETTE = {
    "bg": "#F8FAFC",
    "surface": "#FFFFFF",
    "sidebar_bg": "#0F2942",
    "sidebar_hover": "#1F4E78",
    "sidebar_active": "#2563EB",
    "sidebar_text": "#F1F5F9",
    "sidebar_muted": "#94A3B8",
    "primary": "#1F4E78",
    "primary_hover": "#163A5A",
    "accent": "#2563EB",
    "text": "#0F172A",
    "text_muted": "#475569",
    "border": "#CBD5E1",
    "success_bg": "#DCFCE7",
    "success_fg": "#166534",
    "warning_bg": "#FEF3C7",
    "warning_fg": "#92400E",
    "error_bg": "#FEE2E2",
    "error_fg": "#991B1B",
    "info_bg": "#DBEAFE",
    "info_fg": "#1E40AF",
    "neutral_bg": "#E2E8F0",
}

FONTS = {
    "title": ("Segoe UI", 24, "bold"),
    "subtitle": ("Segoe UI", 14),
    "section": ("Segoe UI", 16, "bold"),
    "body": ("Segoe UI", 13),
    "body_bold": ("Segoe UI", 13, "bold"),
    "small": ("Segoe UI", 12),
    "mono": ("Consolas", 12),
    "sidebar_brand": ("Segoe UI", 17, "bold"),
    "sidebar_group": ("Segoe UI", 11, "bold"),
}

SPACING = {
    "page_pad": 24,
    "card_pad": 16,
    "gap_sm": 6,
    "gap_md": 12,
    "gap_lg": 20,
}

_NATIVE_FONT_SPECS: tuple[tuple[str, str, int, Literal["normal", "bold"]], ...] = (
    ("row", "Segoe UI", 12, "normal"),
    ("tree", "Segoe UI", 12, "normal"),
    ("tree_heading", "Segoe UI", 12, "bold"),
    ("combo", "Segoe UI", 12, "normal"),
    ("tooltip", "Segoe UI", 12, "normal"),
)


class NativeFontRegistry:
    """Mantém fontes tkfont.Font e estilos ttk sincronizados com a escala efetiva em O(1)."""

    _scale: float = 1.0
    _fonts: dict[str, Any] = {}
    _root: Any = None
    _style: Any = None

    @classmethod
    def _root_alive(cls) -> bool:
        if cls._root is None:
            return False
        try:
            return bool(cls._root.winfo_exists())
        except Exception:
            return False

    @classmethod
    def _apply_styles(cls, scale: float) -> None:
        if cls._style is None:
            return
        row_h = max(22, round(26 * scale))
        cls._style.configure("Support.Treeview", font=cls._fonts["tree"], rowheight=row_h)
        cls._style.configure("Support.Treeview.Heading", font=cls._fonts["tree_heading"])
        cls._style.configure("Support.TCombobox", font=cls._fonts["combo"])
        if cls._root is not None:
            with contextlib.suppress(Exception):
                cls._root.option_add("*TCombobox*Listbox.font", cls._fonts["combo"])

    @classmethod
    def init_for_root(cls, root: Any, scale: float) -> None:
        """Inicializa fontes compartilhadas e estilos ttk após criar a janela raiz."""
        import tkinter.font as tkfont
        from tkinter import ttk

        cls._root = root
        cls._scale = scale
        cls._fonts = {
            name: tkfont.Font(
                root=root,
                family=family,
                size=scaled_pixel_font_size(base_px, scale),
                weight=weight,
            )
            for name, family, base_px, weight in _NATIVE_FONT_SPECS
        }
        cls._style = ttk.Style(root)
        cls._apply_styles(scale)

    @classmethod
    def update_scale(cls, scale: float) -> None:
        """Atualiza fontes nativas e rowheight do Treeview sem reconstruir widgets."""
        cls._scale = scale
        if not cls._root_alive() or not cls._fonts:
            return
        for name, _family, base_px, _weight in _NATIVE_FONT_SPECS:
            font_obj = cls._fonts.get(name)
            if font_obj is not None:
                font_obj.configure(size=scaled_pixel_font_size(base_px, scale))
        cls._apply_styles(scale)

    @classmethod
    def current_scale(cls) -> float:
        return cls._scale

    @classmethod
    def font(cls, name: str) -> Any:
        if cls._root_alive() and name in cls._fonts:
            return cls._fonts[name]
        return ("Segoe UI", scaled_pixel_font_size(12, cls._scale))
