"""Testes unitarios da CLI unificada support_utils.cli."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from support_utils import cli


def test_cli_help_and_unknown_command(capsys) -> None:
    assert cli.main(["--help"]) == 0
    assert "Comandos disponiveis" in capsys.readouterr().out

    assert cli.main(["inexistente"]) == 2
    assert "Comando desconhecido" in capsys.readouterr().err


def test_cli_delegates_hub_and_module_subcommands(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[tuple[str, list[str]]] = []

    monkeypatch.setattr(cli, "_run_hub", lambda argv: called.append(("hub", argv)) or 0)
    assert cli.main([]) == 0
    assert cli.main(["--aba", "pdf"]) == 0
    assert cli.main(["hub", "--aba", "gds"]) == 0

    from support_utils.pdf_converter import facade as pdf_facade
    from support_utils.reconciler import facade as rec_facade
    from support_utils.unifier import facade as uni_facade

    monkeypatch.setattr(pdf_facade, "main", lambda argv: called.append(("pdf", argv)) or 0)
    monkeypatch.setattr(uni_facade, "main", lambda argv: called.append(("unificar", argv)) or 0)
    monkeypatch.setattr(rec_facade, "main", lambda argv: called.append(("reconciliar", argv)) or 0)

    assert cli.main(["pdf", "--input", "a.pdf"]) == 0
    assert cli.main(["unificar", "--input-dir", "pasta"]) == 0
    assert cli.main(["reconciliar", "--config", "cfg.json"]) == 0
    assert [name for name, _ in called] == ["hub", "hub", "hub", "pdf", "unificar", "reconciliar"]


def test_cli_gds_preview_apply_and_error(tmp_path: Path, capsys) -> None:
    notas = tmp_path / "notas.csv"
    pd.DataFrame(
        [
            {
                "matricula": "200000001",
                "nome": "Ana Teste",
                "Frequencia": "90",
                "NotaFinal": "8.9",
                "Mencao": "MS",
            }
        ]
    ).to_csv(notas, index=False, encoding="utf-8-sig")

    assert cli.main(["gds", "--input", str(notas), "--preview-only"]) == 0
    assert "elegivel" in capsys.readouterr().out

    out_xlsx = tmp_path / "final_gds.xlsx"
    assert cli.main(["gds", "--input", str(notas), "--output", str(out_xlsx)]) == 0
    assert out_xlsx.exists()

    assert cli.main(["gds", "--input", str(tmp_path / "ausente.csv")]) == 1
    assert "ERRO [gds]" in capsys.readouterr().err


def test_package_and_subpackage_versions_stay_in_sync() -> None:
    import re

    import support_utils
    import support_utils.core as core_pkg
    import support_utils.hub as hub_pkg

    pyproject_text = (Path(__file__).resolve().parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject_text, flags=re.MULTILINE)
    assert match is not None
    expected = match.group(1)
    assert support_utils.__version__ == core_pkg.__version__ == hub_pkg.__version__ == expected
