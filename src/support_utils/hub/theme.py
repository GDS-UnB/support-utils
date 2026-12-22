"""Design tokens minimalistas e acessiveis (WCAG AA) do Hub Grafico."""

from __future__ import annotations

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
    "title": ("Segoe UI", 20, "bold"),
    "subtitle": ("Segoe UI", 11),
    "section": ("Segoe UI", 13, "bold"),
    "body": ("Segoe UI", 10),
    "body_bold": ("Segoe UI", 10, "bold"),
    "small": ("Segoe UI", 9),
    "mono": ("Consolas", 9),
}

SPACING = {
    "page_pad": 24,
    "card_pad": 16,
    "gap_sm": 6,
    "gap_md": 12,
    "gap_lg": 20,
}
