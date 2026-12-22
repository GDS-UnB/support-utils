"""Executa pip-audit falhando apenas em vulnerabilidades com correcao publicada (fix_versions)."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def classify_vulnerabilities(
    payload: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Separa vulnerabilidades em (corrigiveis, sem_patch_upstream)."""
    fixable: list[dict[str, Any]] = []
    unpatched: list[dict[str, Any]] = []

    for dep in payload.get("dependencies", []):
        name = str(dep.get("name", ""))
        version = str(dep.get("version", ""))
        for vuln in dep.get("vulns", []) or []:
            entry = {
                "name": name,
                "version": version,
                "id": str(vuln.get("id", "")),
                "fix_versions": [str(v) for v in (vuln.get("fix_versions") or [])],
            }
            if entry["fix_versions"]:
                fixable.append(entry)
            else:
                unpatched.append(entry)
    return fixable, unpatched


def _append_step_summary(fixable: list[dict[str, Any]], unpatched: list[dict[str, Any]]) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return
    lines = ["### Auditoria de Dependencias (`pip-audit`)"]
    if not fixable and not unpatched:
        lines.append("- Nenhuma vulnerabilidade conhecida encontrada.")
    if fixable:
        lines.append("- **Corrigiveis (bloqueiam CI):**")
        for v in fixable:
            fixes = ", ".join(v["fix_versions"])
            lines.append(f"  - `{v['name']}=={v['version']}` — `{v['id']}` (corrigido em: `{fixes}`)")
    if unpatched:
        lines.append("- **Sem patch upstream ainda (apenas alerta):**")
        for v in unpatched:
            lines.append(f"  - `{v['name']}=={v['version']}` — `{v['id']}` (aguardando correcao upstream)")
    with open(summary_path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def _run_pip_audit(requirements_path: Path) -> dict[str, Any]:
    proc = subprocess.run(
        [sys.executable, "-m", "pip_audit", "-r", str(requirements_path), "--format", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    stdout = proc.stdout.strip()
    if not stdout:
        raise RuntimeError(f"pip-audit nao retornou JSON valido (exit={proc.returncode}): {proc.stderr}")
    data = json.loads(stdout)
    if not isinstance(data, dict):
        raise RuntimeError("Formato JSON inesperado retornado pelo pip-audit.")
    return data


def evaluate_audit(payload: dict[str, Any]) -> int:
    """Imprime relatorio, grava resumo no GitHub Actions e retorna 1 apenas se houver CVE corrigivel."""
    fixable, unpatched = classify_vulnerabilities(payload)
    _append_step_summary(fixable, unpatched)

    if unpatched:
        for v in unpatched:
            msg = (
                f"CVE sem patch upstream ainda: {v['name']}=={v['version']} "
                f"({v['id']}). Aguardando nova versao."
            )
            if os.environ.get("GITHUB_ACTIONS") == "true":
                print(f"::warning::{msg}")
            else:
                print(f"AVISO [pip-audit]: {msg}")

    if fixable:
        print("ERRO [pip-audit]: Vulnerabilidades com correcao disponivel encontradas:")
        for v in fixable:
            fixes = ", ".join(v["fix_versions"])
            print(f"  - {v['name']}=={v['version']} -> {v['id']} (fix: {fixes})")
        return 1

    if not unpatched:
        print("OK [pip-audit]: Nenhuma vulnerabilidade conhecida encontrada.")
    else:
        print(
            f"OK [pip-audit]: 0 vulnerabilidades corrigiveis ({len(unpatched)} sem patch upstream alertada(s))."
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Wrapper do pip-audit que diferencia CVEs sem patch.")
    parser.add_argument("-r", "--requirement", default="requirements.txt", help="Arquivo requirements.txt.")
    parser.add_argument("--json-file", default="", help="Arquivo JSON de saida do pip-audit (uso em testes).")
    args = parser.parse_args(argv)

    if args.json_file:
        payload = json.loads(Path(args.json_file).read_text(encoding="utf-8"))
    else:
        payload = _run_pip_audit(Path(args.requirement))
    return evaluate_audit(payload)


if __name__ == "__main__":
    sys.exit(main())
