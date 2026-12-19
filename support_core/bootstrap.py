"""Verificacao e instalacao automatica do ambiente virtual e dependencias (.venv)."""

from __future__ import annotations

import hashlib
import subprocess
import sys
import threading
import venv
from collections.abc import Callable
from pathlib import Path

ProgressCallback = Callable[[int, int, str], None]

HASH_FILENAME = ".deps_hash"


def get_venv_python(repo_root: Path, windowed: bool = False) -> Path:
    """Retorna o caminho do executavel Python dentro de .venv para o SO atual."""
    venv_dir = repo_root / ".venv"
    if sys.platform.startswith("win"):
        exe_name = "pythonw.exe" if windowed else "python.exe"
        return venv_dir / "Scripts" / exe_name
    return venv_dir / "bin" / "python"


def compute_requirements_hash(requirements_path: Path) -> str:
    """Calcula SHA-256 do arquivo de dependencias para detectar alteracoes."""
    if not requirements_path.exists():
        return ""
    digest = hashlib.sha256()
    digest.update(requirements_path.read_bytes())
    return digest.hexdigest()


def is_environment_ready(
    repo_root: Path,
    requirements_file: str = "requirements.txt",
) -> bool:
    """Verifica rapidamente (<100ms) se .venv existe e corresponde ao hash atual."""
    py_exe = get_venv_python(repo_root)
    if not py_exe.exists():
        return False
    req_path = repo_root / requirements_file
    hash_file = repo_root / ".venv" / HASH_FILENAME
    if not req_path.exists():
        return True
    if not hash_file.exists():
        return False
    expected = compute_requirements_hash(req_path)
    actual = hash_file.read_text(encoding="utf-8").strip()
    return bool(expected and actual == expected)


def _run_step(
    cmd: list[str],
    cwd: Path,
    cancel_event: threading.Event | None = None,
) -> tuple[int, str]:
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    lines: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        if cancel_event is not None and cancel_event.is_set():
            proc.terminate()
            proc.wait(timeout=5)
            return -1, "Instalacao cancelada pelo usuario."
        lines.append(line)
    code = proc.wait()
    return code, "".join(lines)


def ensure_environment(
    repo_root: Path,
    requirements_file: str = "requirements.txt",
    on_progress: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> str:
    """Cria .venv se necessario, instala dependencias e valida os imports principais.

    Retorna o log tecnico acumulado em caso de sucesso; levanta RuntimeError em falha.
    """
    logs: list[str] = []
    req_path = repo_root / requirements_file
    venv_dir = repo_root / ".venv"
    py_exe = get_venv_python(repo_root)

    def report(step: int, total: int, msg: str) -> None:
        if on_progress is not None:
            on_progress(step, total, msg)

    report(1, 3, "Preparando ambiente isolado (.venv)...")
    if not py_exe.exists():
        builder = venv.EnvBuilder(with_pip=True, clear=False)
        builder.create(str(venv_dir))
        logs.append(f"Ambiente virtual criado em: {venv_dir}\n")
    else:
        logs.append(f"Ambiente virtual encontrado em: {venv_dir}\n")

    if cancel_event is not None and cancel_event.is_set():
        raise RuntimeError("Instalacao cancelada pelo usuario.")

    report(2, 3, "Baixando e instalando bibliotecas necessarias...")
    if req_path.exists():
        code, output = _run_step(
            [str(py_exe), "-m", "pip", "install", "--upgrade", "pip"],
            repo_root,
            cancel_event=cancel_event,
        )
        logs.append(output)
        code, output = _run_step(
            [str(py_exe), "-m", "pip", "install", "-r", str(req_path)],
            repo_root,
            cancel_event=cancel_event,
        )
        logs.append(output)
        if code != 0:
            raise RuntimeError(
                "Nao foi possivel instalar as dependencias necessarias.\n"
                "Verifique sua conexao com a internet (ou proxy/firewall) e tente novamente.\n\n"
                + "".join(logs)
            )
    else:
        logs.append(f"Aviso: '{req_path}' nao encontrado; pulando pip install.\n")

    report(3, 3, "Validando recursos instalados...")
    check_code = "import pandas, openpyxl, rapidfuzz, pdfplumber, customtkinter"
    code, output = _run_step(
        [str(py_exe), "-c", check_code],
        repo_root,
        cancel_event=cancel_event,
    )
    logs.append(output)
    if code != 0:
        raise RuntimeError("As bibliotecas foram baixadas, mas uma verificacao falhou.\n\n" + "".join(logs))

    if req_path.exists():
        hash_file = venv_dir / HASH_FILENAME
        hash_file.write_text(compute_requirements_hash(req_path), encoding="utf-8")

    return "".join(logs)
