"""Testes unitarios do wrapper scripts/check_audit.py."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.check_audit import classify_vulnerabilities, evaluate_audit
from scripts.check_audit import main as audit_main


def test_unpatched_cve_warns_and_exits_zero(tmp_path: Path, capsys) -> None:
    payload = {
        "dependencies": [
            {
                "name": "pillow",
                "version": "13.0.0",
                "vulns": [{"id": "CVE-2026-137940", "fix_versions": []}],
            }
        ]
    }
    fixable, unpatched = classify_vulnerabilities(payload)
    assert fixable == []
    assert len(unpatched) == 1

    json_file = tmp_path / "audit.json"
    json_file.write_text(json.dumps(payload), encoding="utf-8")
    assert audit_main(["--json-file", str(json_file)]) == 0
    out = capsys.readouterr().out
    assert "CVE-2026-137940" in out


def test_fixable_cve_fails_ci(capsys) -> None:
    payload = {
        "dependencies": [
            {
                "name": "requests",
                "version": "2.0.0",
                "vulns": [{"id": "CVE-2099-0001", "fix_versions": ["2.32.0"]}],
            }
        ]
    }
    assert evaluate_audit(payload) == 1
    out = capsys.readouterr().out
    assert "2.32.0" in out
