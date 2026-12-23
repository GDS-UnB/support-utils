"""Carregamento seguro de JSON, validacao basica e resolucao de caminhos relativos."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any


def resolve_path(path_str: str, base_dirs: Sequence[Path]) -> Path:
    """Resolve um caminho relativo contra os diretorios base candidatos."""
    raw = path_str.strip()
    p = Path(raw)
    if p.is_absolute():
        return p
    if not base_dirs:
        return p.resolve()
    for base in base_dirs:
        candidate = (base / p).resolve()
        if candidate.exists():
            return candidate
    for base in base_dirs:
        for anc in p.parents:
            if anc != Path(".") and (base / anc).exists():
                return (base / p).resolve()
    return (base_dirs[0] / p).resolve()


def load_json_config(config_path: Path) -> dict[str, Any]:
    """Carrega um arquivo JSON com mensagens de erro claras para usuarios."""
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo de configuracao nao encontrado: {path}")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"O arquivo de configuracao '{path.name}' possui erro de formatacao JSON "
            f"na linha {exc.lineno}, coluna {exc.colno}: {exc.msg}."
        ) from exc
    if not isinstance(data, dict):
        raise ValueError(
            f"O arquivo de configuracao '{path.name}' deve conter um objeto JSON na raiz ({{...}})."
        )
    return data


def save_json_config(data: Mapping[str, Any], target_path: Path) -> Path:
    """Persiste um dicionario de configuracao em JSON UTF-8 legivel."""
    path = Path(target_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(dict(data), f, ensure_ascii=False, indent=2)
    return path


def validate_required_keys(
    config: Mapping[str, Any], required_keys: Sequence[str], context: str = "configuracao"
) -> None:
    """Garante que todas as chaves obrigatorias existam e nao sejam vazias."""
    missing: list[str] = []
    for key in required_keys:
        val = config.get(key)
        if val is None or (isinstance(val, str) and not val.strip()):
            missing.append(key)
    if missing:
        joined = ", ".join(missing)
        raise ValueError(f"Campos obrigatorios ausentes ou vazios em {context}: {joined}.")
