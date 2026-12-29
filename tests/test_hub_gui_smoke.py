"""Smoke tests estruturais da interface grafica (SupportHubApp + CustomTkinter)."""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path
from types import SimpleNamespace

import pytest

from support_utils.hub.presenters import FriendlyError
from support_utils.hub.theme import NativeFontRegistry
from tests.helpers_synthetic import create_semester_dataset

_NO_DISPLAY_MARKERS = (
    "no display",
    "couldn't connect to display",
    "cannot open display",
    "can't find a usable init.tcl",
)


def _create_hub_app():
    try:
        import tkinter as tk

        from support_utils.hub.app import SupportHubApp
    except ModuleNotFoundError as exc:
        if not os.environ.get("CI") and exc.name in ("_tkinter", "tkinter"):
            pytest.skip(f"Ambiente local sem Tkinter instalado: {exc}")
        raise

    try:
        app = SupportHubApp(initial_tab="home")
    except tk.TclError as exc:
        msg = str(exc).lower()
        if not os.environ.get("CI") and any(marker in msg for marker in _NO_DISPLAY_MARKERS):
            pytest.skip(f"Ambiente local sem display Tkinter disponivel: {exc}")
        raise

    app.withdraw()
    app.update_idletasks()
    return app


@pytest.fixture(scope="module")
def hub_app() -> Generator:
    app = _create_hub_app()
    try:
        yield app
    finally:
        try:
            app._on_close()
        except Exception:
            pass


@pytest.mark.gui
def test_gui_all_tabs_render_without_empty_200px_frames(hub_app) -> None:
    import customtkinter as ctk

    for tab in ("home", "pdf", "union", "reconciliar", "aprovar", "gds"):
        hub_app.show_tab(tab)
        hub_app.update_idletasks()
        view = hub_app._views[tab]

        empty_big: list[tuple[str, int]] = []
        stack = [(tab, view)]
        while stack:
            path, widget = stack.pop()
            if (
                isinstance(widget, ctk.CTkFrame)
                and not isinstance(widget, ctk.CTkScrollableFrame)
                and len(widget.winfo_children()) == 0
                and widget.winfo_manager() == "pack"
                and widget.winfo_reqheight() >= 100
            ):
                empty_big.append((path, widget.winfo_reqheight()))
            for idx, child in enumerate(widget.winfo_children()):
                stack.append((f"{path}.{type(child).__name__}[{idx}]", child))

        assert empty_big == [], f"Frames vazios >= 100px encontrados em {tab}: {empty_big}"
        if hasattr(view, "_footer_frame"):
            footer_h = view._footer_frame.winfo_reqheight()
            if tab in ("aprovar", "gds"):
                assert footer_h < 90, f"Rodape alto demais em {tab}: {footer_h}px"
            else:
                assert footer_h < 230, f"Rodape alto demais em {tab}: {footer_h}px"


@pytest.mark.gui
def test_gui_error_card_lifecycle_and_union_pager(hub_app) -> None:
    err = FriendlyError(
        what_happened="Erro de teste",
        how_to_fix="Tente novamente.",
        technical_details="trace sintetico",
    )
    for tab in ("aprovar", "pdf"):
        hub_app.show_tab(tab)
        hub_app.update_idletasks()
        view = hub_app._views[tab]
        base_h = view._footer_frame.winfo_reqheight()

        view.show_error(err, on_retry=lambda: None)
        hub_app.update_idletasks()
        assert view._error_slot.winfo_manager() == "pack"
        assert view._error_widget is not None
        slaves = view._footer_frame.pack_slaves()
        assert slaves.index(view._error_slot) < slaves.index(view._footer_sep)
        assert view._footer_frame.winfo_reqheight() > base_h

        view.clear_error()
        hub_app.update_idletasks()
        assert view._error_widget is None
        assert view._error_slot.winfo_manager() == ""
        assert view._footer_frame.winfo_reqheight() == base_h

    hub_app.show_tab("union")
    hub_app.update_idletasks()
    uv = hub_app._views["union"]
    assert uv._pager_bar.winfo_manager() == ""
    uv._presenter.state.tables = [SimpleNamespace(error=None) for _ in range(4)]
    uv._render_pager(4)
    hub_app.update_idletasks()
    assert uv._pager_bar.winfo_manager() == "pack"
    uv._presenter.state.tables = []
    uv._render_pager(0)
    hub_app.update_idletasks()
    assert uv._pager_bar.winfo_manager() == ""


@pytest.mark.gui
def test_gui_zoom_rescaling_and_cross_tab_handoff(hub_app, tmp_path: Path) -> None:
    row_font = NativeFontRegistry.font("row")

    hub_app._on_zoom_change("125%")
    hub_app.update_idletasks()
    size_125 = abs(int(row_font.cget("size")))

    hub_app._on_zoom_change("90%")
    hub_app.update_idletasks()
    size_90 = abs(int(row_font.cget("size")))
    assert size_125 > size_90

    hub_app._on_zoom_change("100%")
    hub_app.update_idletasks()

    ds = create_semester_dataset(tmp_path / "gui_ds")
    hub_app._send_to_approval(str(ds["base_notas"]), "")
    hub_app.update_idletasks()
    assert hub_app._active_tab == "aprovar"
    assert hub_app._views["aprovar"]._base_var.get() == str(ds["base_notas"])

    hub_app._send_to_gds(str(ds["base_notas"]))
    hub_app.update_idletasks()
    assert hub_app._active_tab == "gds"
    assert hub_app._views["gds"]._file_var.get() == str(ds["base_notas"])
