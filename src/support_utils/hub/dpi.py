"""Utilitários multiplataforma de Per-Monitor DPI v2 e escalonamento seletivo do CustomTkinter."""

from __future__ import annotations

import contextlib
import ctypes
import sys
from typing import Any

import customtkinter as ctk
from customtkinter.windows.widgets.scaling import ScalingTracker

from support_utils.hub.presenters.base import DEFAULT_DPI

_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
_PROCESS_PER_MONITOR_DPI_AWARE = 2
_PROCESS_SYSTEM_DPI_AWARE = 1
_MONITOR_DEFAULTTONEAREST = 2
_MDT_EFFECTIVE_DPI = 0


def _get_windll() -> Any | None:
    if not sys.platform.startswith("win"):
        return None
    return getattr(ctypes, "windll", None)


def enable_per_monitor_dpi_awareness() -> None:
    """Desativa o loop global do CTk e habilita Per-Monitor DPI v2 no Windows."""
    ctk.deactivate_automatic_dpi_awareness()
    windll = _get_windll()
    if windll is None:
        return

    from ctypes import wintypes

    with contextlib.suppress(Exception):
        fn_ctx = getattr(windll.user32, "SetProcessDpiAwarenessContext", None)
        if fn_ctx is not None:
            fn_ctx.argtypes = [wintypes.HANDLE]
            fn_ctx.restype = wintypes.BOOL
            if fn_ctx(wintypes.HANDLE(_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)):
                return

    with contextlib.suppress(Exception):
        if windll.shcore.SetProcessDpiAwareness(_PROCESS_PER_MONITOR_DPI_AWARE) == 0:
            return

    with contextlib.suppress(Exception):
        windll.shcore.SetProcessDpiAwareness(_PROCESS_SYSTEM_DPI_AWARE)


def get_system_dpi() -> float:
    """Retorna o DPI do monitor principal no Windows, ou 96.0 nos demais sistemas."""
    windll = _get_windll()
    if windll is None:
        return DEFAULT_DPI
    with contextlib.suppress(Exception):
        fn_sys = getattr(windll.user32, "GetDpiForSystem", None)
        if fn_sys is not None:
            val = float(fn_sys())
            if val > 0:
                return val
    return DEFAULT_DPI


def get_window_dpi(hwnd: int) -> float:
    """Consulta o DPI efetivo do monitor onde a janela está posicionada."""
    windll = _get_windll()
    if windll is None or hwnd <= 0:
        return DEFAULT_DPI

    from ctypes import wintypes

    with contextlib.suppress(Exception):
        fn_win = getattr(windll.user32, "GetDpiForWindow", None)
        if fn_win is not None:
            fn_win.argtypes = [wintypes.HWND]
            fn_win.restype = wintypes.UINT
            val = float(fn_win(wintypes.HWND(hwnd)))
            if val > 0:
                return val

    with contextlib.suppress(Exception):
        monitor = windll.user32.MonitorFromWindow(
            wintypes.HWND(hwnd), wintypes.DWORD(_MONITOR_DEFAULTTONEAREST)
        )
        dpi_x = wintypes.UINT()
        dpi_y = wintypes.UINT()
        res = windll.shcore.GetDpiForMonitor(
            monitor, _MDT_EFFECTIVE_DPI, ctypes.byref(dpi_x), ctypes.byref(dpi_y)
        )
        if res == 0 and dpi_x.value > 0:
            return float(dpi_x.value)

    return get_system_dpi()


def get_monitor_work_area(hwnd: int, fallback_w: int, fallback_h: int) -> tuple[int, int]:
    """Retorna (largura, altura) úteis do monitor da janela no Windows (exclui barra de tarefas)."""
    windll = _get_windll()
    if windll is None or hwnd <= 0:
        return fallback_w, fallback_h

    from ctypes import wintypes

    class _MonitorInfo(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    with contextlib.suppress(Exception):
        monitor = windll.user32.MonitorFromWindow(
            wintypes.HWND(hwnd), wintypes.DWORD(_MONITOR_DEFAULTTONEAREST)
        )
        info = _MonitorInfo()
        info.cbSize = ctypes.sizeof(info)
        if windll.user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            width = int(info.rcWork.right - info.rcWork.left)
            height = int(info.rcWork.bottom - info.rcWork.top)
            if width > 0 and height > 0:
                return width, height

    return fallback_w, fallback_h


def set_initial_ctk_scaling(scale: float) -> None:
    """Define escala inicial do CustomTkinter antes da criação dos widgets (custo zero)."""
    safe = max(0.4, scale)
    ScalingTracker.widget_scaling = safe
    ScalingTracker.window_scaling = safe


def _belongs_to_any(widget: Any, roots: set[Any], stop_window: Any) -> bool:
    current = widget
    while current is not None and current is not stop_window:
        if current in roots:
            return True
        current = getattr(current, "master", None)
    return False


def _callback_owner(callback: Any) -> Any:
    return getattr(callback, "__self__", None)


def apply_selective_ctk_scaling(
    window: Any,
    scale: float,
    *,
    skip_roots: set[Any] | None = None,
    only_root: Any | None = None,
) -> None:
    """Atualiza escala do CTk em passe único, priorizando o chrome e a aba visível."""
    safe = max(0.4, scale)
    ScalingTracker.widget_scaling = safe
    ScalingTracker.window_scaling = safe

    callbacks = list(ScalingTracker.window_widgets_dict.get(window, ()))
    only_set = {only_root} if only_root is not None else None
    skip_set = skip_roots or set()

    for cb in callbacks:
        owner = _callback_owner(cb)
        if only_set is not None:
            if not _belongs_to_any(owner, only_set, window):
                continue
        elif skip_set and _belongs_to_any(owner, skip_set, window):
            continue
        with contextlib.suppress(Exception):
            cb(safe, safe)
