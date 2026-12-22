"""Testes unitarios do sincronizador scripts/sync_deps.py."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts import sync_deps


def test_export_requirements_text_normalizes_output(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_ok = subprocess.CompletedProcess(
        args=[], returncode=0, stdout="pandas==2.2.3\r\nopenpyxl==3.1.5\r\n", stderr=""
    )
    monkeypatch.setattr(sync_deps.subprocess, "run", lambda *a, **kw: fake_ok)
    text = sync_deps.export_requirements_text()
    assert text.startswith("# AUTO-GENERATED")
    assert "\r" not in text
    assert "pandas==2.2.3\nopenpyxl==3.1.5\n" in text

    fake_fail = subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr="lock error")
    monkeypatch.setattr(sync_deps.subprocess, "run", lambda *a, **kw: fake_fail)
    with pytest.raises(RuntimeError, match="uv export"):
        sync_deps.export_requirements_text()


def test_sync_deps_write_and_check_modes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    req_file = tmp_path / "requirements.txt"
    monkeypatch.setattr(sync_deps, "_REQUIREMENTS_FILE", req_file)
    monkeypatch.setattr(sync_deps, "export_requirements_text", lambda: "# header\npandas==2.2.3\n")

    assert sync_deps.main(["--check"]) == 1
    assert "nao encontrado" in capsys.readouterr().err

    assert sync_deps.main([]) == 0
    assert req_file.read_text(encoding="utf-8") == "# header\npandas==2.2.3\n"
    assert sync_deps.main(["--check"]) == 0

    req_file.write_text("# header\npandas==2.2.0\n", encoding="utf-8")
    assert sync_deps.main(["--check"]) == 1
    assert "dessincronizado" in capsys.readouterr().err
