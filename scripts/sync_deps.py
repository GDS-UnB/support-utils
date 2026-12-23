"""Deriva ou verifica 'requirements.txt' a partir de 'pyproject.toml' e 'uv.lock'."""

from __future__ import annotations

import argparse
import difflib
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_REQUIREMENTS_FILE = _REPO_ROOT / "requirements.txt"
_HEADER = "# AUTO-GENERATED from pyproject.toml & uv.lock via scripts/sync_deps.py — DO NOT EDIT MANUALLY.\n"
_UV_EXPORT_CMD = [
    "uv",
    "export",
    "--frozen",
    "--no-dev",
    "--no-hashes",
    "--no-emit-project",
    "--no-annotate",
    "--no-header",
]


def export_requirements_text() -> str:
    """Executa 'uv export' e retorna o conteudo normalizado de requirements.txt."""
    proc = subprocess.run(
        _UV_EXPORT_CMD,
        cwd=str(_REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Falha ao executar 'uv export' (exit={proc.returncode}): {proc.stderr.strip()}")
    body = proc.stdout.replace("\r\n", "\n").strip()
    return f"{_HEADER}{body}\n" if body else _HEADER


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Mantem requirements.txt derivado automaticamente de pyproject.toml e uv.lock."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Nao altera arquivos; retorna codigo 1 se requirements.txt estiver dessincronizado.",
    )
    args = parser.parse_args(argv)

    expected = export_requirements_text()
    if args.check:
        if not _REQUIREMENTS_FILE.exists():
            print("ERRO [sync_deps]: 'requirements.txt' nao encontrado.", file=sys.stderr)
            return 1
        actual = _REQUIREMENTS_FILE.read_text(encoding="utf-8").replace("\r\n", "\n")
        if actual != expected:
            diff = "".join(
                difflib.unified_diff(
                    actual.splitlines(keepends=True),
                    expected.splitlines(keepends=True),
                    fromfile="requirements.txt (atual)",
                    tofile="requirements.txt (esperado via uv.lock)",
                )
            )
            print(
                "ERRO [sync_deps]: 'requirements.txt' esta dessincronizado com 'uv.lock'.\n"
                "Execute 'python scripts/sync_deps.py' e commite o arquivo atualizado.\n\n" + diff,
                file=sys.stderr,
            )
            return 1
        print("OK [sync_deps]: requirements.txt esta sincronizado com pyproject.toml e uv.lock.")
        return 0

    _REQUIREMENTS_FILE.write_text(expected, encoding="utf-8", newline="\n")
    print(f"OK [sync_deps]: {_REQUIREMENTS_FILE.name} atualizado a partir de uv.lock.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
