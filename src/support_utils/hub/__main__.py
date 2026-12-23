"""Permite executar o Hub Grafico com 'python -m support_hub'."""

from __future__ import annotations

import sys

from support_utils.hub.app import main

if __name__ == "__main__":
    sys.exit(main())
