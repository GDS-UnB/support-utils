#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_BIN="${APP_DIR}/CentralSuporteGDS"

if [[ ! -f "${APP_BIN}" ]]; then
  echo "[ERRO] Executavel nao encontrado em: ${APP_BIN}" >&2
  exit 1
fi

chmod +x "${APP_BIN}"

APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DESKTOP_FILE="${APPS_DIR}/central-suporte-gds.desktop"
mkdir -p "${APPS_DIR}"

cat > "${DESKTOP_FILE}" <<EOF
[Desktop Entry]
Type=Application
Name=Central de Suporte GDS
Comment=Ferramentas de suporte do Guardiões da Saúde (UnB)
Exec="${APP_BIN}"
Path=${APP_DIR}
Terminal=false
Categories=Office;Utility;
EOF

chmod +x "${DESKTOP_FILE}"
echo "Atalho criado com sucesso em: ${DESKTOP_FILE}"
