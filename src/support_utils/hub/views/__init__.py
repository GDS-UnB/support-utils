"""Telas minimalistas do Hub Grafico Unificado (alinhadas as 10 Heuristicas de Nielsen)."""

from .approval_view import ApprovalView
from .gds_view import GdsView
from .home_view import HomeView
from .pdf_view import PdfView
from .reconcile_view import ReconcileView
from .union_view import UnionView

__all__ = [
    "ApprovalView",
    "GdsView",
    "HomeView",
    "PdfView",
    "ReconcileView",
    "UnionView",
]
