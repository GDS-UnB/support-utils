"""Presenters MVP desacoplados da camada grafica (100% testaveis sem display)."""

from __future__ import annotations

from .approval_presenter import ApprovalPresenter, DecisionDetail, DecisionFilterMode
from .base import (
    DEFAULT_DPI,
    ZOOM_PRESETS,
    FriendlyError,
    TaskEvent,
    TaskRunner,
    clamp_window_geometry,
    compute_effective_scale,
    nearest_zoom_label,
    parse_ui_scale_env,
    parse_zoom_label,
    scaled_pixel_font_size,
    translate_exception,
)
from .gds_presenter import GdsPresenter, count_blocked_by_frequency, detect_gds_columns
from .pdf_presenter import PdfPresenter
from .reconcile_presenter import ReconcilePresenter
from .union_presenter import UnionPresenter, parse_order_input

__all__ = [
    "DEFAULT_DPI",
    "ZOOM_PRESETS",
    "ApprovalPresenter",
    "DecisionDetail",
    "DecisionFilterMode",
    "FriendlyError",
    "GdsPresenter",
    "PdfPresenter",
    "ReconcilePresenter",
    "TaskEvent",
    "TaskRunner",
    "UnionPresenter",
    "clamp_window_geometry",
    "compute_effective_scale",
    "count_blocked_by_frequency",
    "detect_gds_columns",
    "nearest_zoom_label",
    "parse_order_input",
    "parse_ui_scale_env",
    "parse_zoom_label",
    "scaled_pixel_font_size",
    "translate_exception",
]
