"""Testes unitarios do modulo de entrypoint e --self-check congelado (support_utils.frozen)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from support_utils import frozen


def test_ensure_stdio_replaces_none_streams(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    try:
        frozen.ensure_stdio()
        assert sys.stdout is not None
        assert sys.stderr is not None
        assert sys.stdout.writable()
        assert sys.stderr.writable()
    finally:
        for stream in (sys.stdout, sys.stderr):
            if stream is not None and not stream.closed:
                stream.close()


def test_run_self_check_success_and_error_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Caminho feliz completo (inclui spawn real de worker PDF)
    assert frozen.run_self_check() == 0
    assert "SELF-CHECK OK (support-utils v" in capsys.readouterr().out

    # Erro: configs/ ausente
    monkeypatch.setattr(frozen, "get_app_root", lambda: tmp_path)
    assert frozen.run_self_check() == 1
    assert "configs nao encontrado" in capsys.readouterr().err

    # Erro: tema do customtkinter ausente
    (tmp_path / "configs").mkdir()
    import customtkinter

    fake_ctk_init = tmp_path / "ctk" / "__init__.py"
    fake_ctk_init.parent.mkdir()
    fake_ctk_init.write_text("", encoding="utf-8")
    monkeypatch.setattr(customtkinter, "__file__", str(fake_ctk_init))
    assert frozen.run_self_check() == 1
    assert "tema do customtkinter ausente" in capsys.readouterr().err

    # Erro: worker spawn falha
    theme_dir = tmp_path / "ctk" / "assets" / "themes"
    theme_dir.mkdir(parents=True)
    (theme_dir / "blue.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(frozen, "_verify_worker_spawn", lambda: "falha simulada")
    assert frozen.run_self_check() == 1
    assert "falha simulada" in capsys.readouterr().err


def test_run_frozen_entrypoint_routing(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, list[str]]] = []

    monkeypatch.setattr(frozen, "run_self_check", lambda: calls.append(("self_check", [])) or 0)

    from support_utils import cli
    from support_utils.hub import app as hub_app

    monkeypatch.setattr(cli, "main", lambda args: calls.append(("cli", list(args))) or 0)
    monkeypatch.setattr(hub_app, "main", lambda args: calls.append(("hub", list(args))) or 0)

    assert frozen.run_frozen_entrypoint(["--self-check"]) == 0
    assert frozen.run_frozen_entrypoint(["--help"]) == 0
    assert frozen.run_frozen_entrypoint(["pdf", "--input", "a.pdf"]) == 0
    assert frozen.run_frozen_entrypoint([]) == 0
    assert frozen.run_frozen_entrypoint(["--aba", "home"]) == 0

    assert calls == [
        ("self_check", []),
        ("cli", ["--help"]),
        ("cli", ["pdf", "--input", "a.pdf"]),
        ("hub", []),
        ("hub", ["--aba", "home"]),
    ]
