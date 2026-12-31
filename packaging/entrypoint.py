"""Entrypoint fino para builds congelados (PyInstaller --onedir)."""

from __future__ import annotations

import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from support_utils.frozen import run_frozen_entrypoint

    raise SystemExit(run_frozen_entrypoint())
