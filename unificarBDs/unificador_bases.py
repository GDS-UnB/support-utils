"""Wrapper retrocompativel para unificador_bases.py.

Recomendacao: para uso grafico com UNION posicional estilo PowerBI,
abra 'executar_suporte.bat' na raiz do repositorio.
"""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent
for _p in (_SCRIPT_DIR, _REPO_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from unificar import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
