#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"

find_python() {
  if [[ -x ".venv/bin/python" ]]; then
    echo ".venv/bin/python"
    return 0
  fi
  for cmd in python3 python; do
    if command -v "$cmd" >/dev/null 2>&1; then
      if "$cmd" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then
        echo "$cmd"
        return 0
      fi
    fi
  done
  return 1
}

if ! BASE_PY="$(find_python)"; then
  echo "[ERRO] Python 3.10 ou superior nao encontrado. Instale o Python 3.10+ (e python3-tk no Linux) e tente novamente." >&2
  exit 1
fi

"$BASE_PY" -m support_utils.hub.bootstrap_splash
exec ".venv/bin/python" -m support_utils "$@"
