"""Utilitarios multiplataforma de sistema operacional e logging padronizado."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


def configure_logging(verbose: bool = False) -> None:
    """Configura formato padrao de logging para CLI e modulos."""
    level = logging.DEBUG if verbose else logging.INFO
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(
            level=level,
            format="%(asctime)s - %(levelname)s - %(message)s",
        )
    else:
        root.setLevel(level)


def get_app_root(anchor: Path | None = None) -> Path:
    """Retorna a raiz do projeto em modo dev ou a pasta de recursos em build congelado (PyInstaller)."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        meipass_raw = getattr(sys, "_MEIPASS", None)
        if meipass_raw:
            meipass = Path(meipass_raw)
            if (meipass / "configs").exists():
                return meipass
            if (exe_dir / "configs").exists():
                return exe_dir
            return meipass
        return exe_dir

    ref = Path(anchor).resolve() if anchor is not None else Path(__file__).resolve()
    return ref.parents[3]


def open_path_cross_platform(path: Path) -> bool:
    """Abre um arquivo ou pasta no aplicativo padrao do sistema operacional.

    Retorna True em caso de sucesso e False se nao for possivel abrir.
    """
    target = Path(path)
    if not target.exists():
        logger.warning("Caminho nao encontrado para abertura: %s", target)
        return False

    try:
        if sys.platform.startswith("win") and hasattr(os, "startfile"):
            os.startfile(str(target))
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(target)])
            return True
        subprocess.Popen(["xdg-open", str(target)])
        return True
    except OSError as err:
        logger.warning("Nao foi possivel abrir '%s' automaticamente: %s", target, err)
        return False
