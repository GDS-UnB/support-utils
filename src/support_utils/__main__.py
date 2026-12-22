"""Permite executar o pacote via 'python -m support_utils'."""

from __future__ import annotations

import sys

from support_utils.cli import main

if __name__ == "__main__":
    sys.exit(main())
