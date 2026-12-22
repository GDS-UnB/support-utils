"""Testes unitarios do verificador scripts/check_pii.py (100% dados sinteticos)."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import check_pii


def _make_synthetic_valid_cpf() -> str:
    base = [5, 2, 9, 9, 8, 2, 2, 4, 7]
    for _ in range(2):
        total = sum(d * (len(base) + 1 - i) for i, d in enumerate(base))
        check = (total * 10) % 11
        base.append(0 if check == 10 else check)
    return "".join(str(d) for d in base)


def test_is_valid_cpf_checks_digits() -> None:
    assert check_pii.is_valid_cpf(_make_synthetic_valid_cpf()) is True
    assert check_pii.is_valid_cpf("11111111111") is False
    assert check_pii.is_valid_cpf("12345") is False
    assert check_pii.is_valid_cpf("90000000001") is False


def test_scan_text_detects_personal_email_and_cpf_and_allows_synthetic() -> None:
    fake_personal = "usuario.teste" + "@" + "gmail" + ".com"
    fake_corp = "equipe" + "@" + "exemplo.local"
    valid_cpf = _make_synthetic_valid_cpf()

    violations = check_pii.scan_text(f"{fake_personal} {fake_corp} {valid_cpf} 90000000001", "sample.txt")
    assert any("e-mail pessoal" in v for v in violations)
    assert any("possivel CPF" in v for v in violations)
    assert all("exemplo.local" not in v for v in violations)
    assert all("90000000001" not in v for v in violations)


def test_scan_repository_reports_clean_and_violations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clean = tmp_path / "clean.py"
    clean.write_text("value = '90000000001'\n", encoding="utf-8")
    monkeypatch.setattr(check_pii, "tracked_files", lambda: [clean])
    assert check_pii.scan_repository() == 0

    dirty = tmp_path / "dirty.txt"
    dirty.write_text("contato: " + "alguem" + "@" + "hotmail" + ".com\n", encoding="utf-8")
    monkeypatch.setattr(check_pii, "tracked_files", lambda: [dirty])
    assert check_pii.scan_repository() == 1
