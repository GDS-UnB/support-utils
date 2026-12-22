"""Testes unitarios do wrapper scripts/check_audit.py."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from scripts import check_audit


def test_unpatched_cve_warns_and_exits_zero(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    payload = {
        "dependencies": [
            {
                "name": "pillow",
                "version": "13.0.0",
                "vulns": [{"id": "CVE-2026-137940", "fix_versions": []}],
            }
        ]
    }
    fixable, unpatched = check_audit.classify_vulnerabilities(payload)
    assert fixable == []
    assert len(unpatched) == 1

    monkeypatch.setattr(check_audit, "_run_pip_audit", lambda mode="requirements": payload)
    assert check_audit.main(["--mode", "requirements"]) == 0
    out = capsys.readouterr().out
    assert "CVE-2026-137940" in out


def test_fixable_cve_fails_ci(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    payload = {
        "dependencies": [
            {
                "name": "requests",
                "version": "2.0.0",
                "vulns": [
                    {"id": "CVE-2099-0001", "fix_versions": ["2.32.0"]},
                    {"id": "CVE-2099-0002", "fix_versions": []},
                ],
            }
        ]
    }
    assert check_audit.evaluate_audit(payload) == 1
    out = capsys.readouterr().out
    assert "2.32.0" in out
    assert "::warning::" in out
    assert summary.exists()
    summary_text = summary.read_text(encoding="utf-8")
    assert "Corrigiveis" in summary_text
    assert "Sem patch upstream" in summary_text


def test_clean_audit_returns_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    summary = tmp_path / "clean_summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert check_audit.evaluate_audit({"dependencies": []}) == 0
    assert "Nenhuma vulnerabilidade" in capsys.readouterr().out
    assert "Nenhuma vulnerabilidade" in summary.read_text(encoding="utf-8")


def test_run_pip_audit_parses_json_and_handles_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_ok = subprocess.CompletedProcess(
        args=[], returncode=0, stdout=json.dumps({"dependencies": []}), stderr=""
    )
    monkeypatch.setattr(check_audit.subprocess, "run", lambda *a, **kw: fake_ok)
    assert check_audit._run_pip_audit("requirements") == {"dependencies": []}
    assert check_audit._run_pip_audit("environment") == {"dependencies": []}

    fake_empty = subprocess.CompletedProcess(args=[], returncode=2, stdout="", stderr="boom")
    monkeypatch.setattr(check_audit.subprocess, "run", lambda *a, **kw: fake_empty)
    with pytest.raises(RuntimeError, match="pip-audit nao retornou JSON"):
        check_audit._run_pip_audit("requirements")

    fake_bad_type = subprocess.CompletedProcess(args=[], returncode=0, stdout="[]", stderr="")
    monkeypatch.setattr(check_audit.subprocess, "run", lambda *a, **kw: fake_bad_type)
    with pytest.raises(RuntimeError, match="Formato JSON inesperado"):
        check_audit._run_pip_audit("requirements")
