"""Entry point CLI e Fachada (Facade) para unificacao vertical (UNION) e validacao."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent
for _p in (_SCRIPT_DIR, _REPO_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from unificador import (  # noqa: E402
    PositionalUnionPlan,
    UnificationEngine,
    UnificationOptions,
    UnificationResult,
    ValidationRuleSpec,
    export_unification_result,
)

from support_core.config import load_json_config, resolve_path  # noqa: E402
from support_core.os_utils import configure_logging, open_path_cross_platform  # noqa: E402

logger = logging.getLogger(__name__)


def options_from_config(cfg: dict[str, Any], output_format_override: str = "") -> UnificationOptions:
    """Converte dicionario JSON (legado ou novo) em UnificationOptions."""
    raw_mapping = cfg.get("column_mapping") or cfg.get("mapeamento_colunas") or {}
    col_mapping = {str(k): tuple(str(v) for v in vs) for k, vs in raw_mapping.items()}

    raw_plan = cfg.get("positional_union") or cfg.get("union_posicional")
    plan = PositionalUnionPlan.from_dict(raw_plan) if raw_plan else None

    raw_vals = cfg.get("validations") or cfg.get("validacoes") or []
    validations = tuple(ValidationRuleSpec.from_dict(r) for r in raw_vals)

    raw_dedup = cfg.get("deduplication") or cfg.get("deduplicacao") or {}
    dedup_mode = str(raw_dedup.get("mode") or raw_dedup.get("modo") or "nenhuma")
    dedup_keys = tuple(str(k) for k in (raw_dedup.get("keys") or raw_dedup.get("chaves") or ()))

    out_fmt = output_format_override or str(cfg.get("output_format") or cfg.get("formato_saida") or "xlsx")
    err_policy = str(cfg.get("read_error_policy") or cfg.get("erro_leitura") or "interromper")
    return UnificationOptions(
        include_origin=bool(cfg.get("include_origin", cfg.get("incluir_origem", True))),
        output_format=out_fmt,  # type: ignore[arg-type]
        read_error_policy=err_policy,  # type: ignore[arg-type]
        column_mapping=col_mapping,
        positional_plan=plan,
        validations=validations,
        deduplication_mode=dedup_mode,  # type: ignore[arg-type]
        deduplication_keys=dedup_keys,
        excel_engine=str(cfg.get("excel_engine", "openpyxl")),
        sheet_name=cfg.get("sheet_name", 0),
    )


class UnifierFacade:
    """Fachada de alto nivel para execucao via CLI ou Hub Grafico."""

    def __init__(self, engine: UnificationEngine | None = None) -> None:
        self._engine = engine or UnificationEngine()

    def run_directory(
        self,
        input_dir: Path,
        output_dir: Path,
        options: UnificationOptions,
    ) -> tuple[UnificationResult, tuple[Path, ...]]:
        result = self._engine.unify_directory(input_dir, options=options)
        written = export_unification_result(result, output_dir, output_format=options.output_format)
        return result, written


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    parser = argparse.ArgumentParser(description="Unifica (UNION) e valida planilhas CSV/XLSX.")
    parser.add_argument("--config", type=str, default="", help="Caminho para JSON de configuracao.")
    parser.add_argument(
        "--input-dir", "--input_dir", dest="input_dir", type=str, default="", help="Pasta de entrada."
    )
    parser.add_argument(
        "--output-dir", "--output_dir", dest="output_dir", type=str, default="", help="Pasta de saida."
    )
    parser.add_argument(
        "--output-format",
        "--output_format",
        dest="output_format",
        type=str,
        choices=["csv", "xlsx", "ambos"],
        default="",
        help="Formato de saida.",
    )
    parser.add_argument(
        "--no-origin", "--no_origin", dest="no_origin", action="store_true", help="Nao adiciona ORIGEM."
    )
    parser.add_argument("--abrir", action="store_true", help="Abre a pasta de saida ao concluir.")
    args = parser.parse_args(argv)

    cfg: dict[str, Any] = {}
    base_dirs = [Path.cwd(), _SCRIPT_DIR, _REPO_ROOT]
    if args.config:
        cfg_path = Path(args.config).resolve()
        try:
            cfg = load_json_config(cfg_path)
            base_dirs = [cfg_path.parent, _REPO_ROOT, Path.cwd()]
        except Exception as exc:
            logger.error("Erro ao carregar configuracao: %s", exc)
            return 1

    raw_input = args.input_dir or str(cfg.get("input_dir") or cfg.get("pasta_entrada") or "")
    if not raw_input.strip():
        logger.error("Informe a pasta de entrada (--input-dir ou 'input_dir' no JSON).")
        return 1

    input_dir = resolve_path(raw_input, base_dirs)
    raw_out = args.output_dir or str(cfg.get("output_dir") or cfg.get("pasta_saida") or "output")
    out_path = Path(raw_out)
    output_dir = out_path if out_path.is_absolute() else (input_dir / out_path)

    try:
        base_opts = options_from_config(cfg, output_format_override=args.output_format)
        opts = (
            UnificationOptions(
                include_origin=False,
                output_format=base_opts.output_format,
                read_error_policy=base_opts.read_error_policy,
                column_mapping=base_opts.column_mapping,
                positional_plan=base_opts.positional_plan,
                validations=base_opts.validations,
                deduplication_mode=base_opts.deduplication_mode,
                deduplication_keys=base_opts.deduplication_keys,
                excel_engine=base_opts.excel_engine,
                sheet_name=base_opts.sheet_name,
            )
            if args.no_origin
            else base_opts
        )
        result, written = UnifierFacade().run_directory(input_dir, output_dir, opts)
    except Exception as exc:
        logger.error("Falha na unificacao: %s", exc)
        return 1

    logger.info(
        "Unificacao concluida: %d validas | %d inconformidades | %d duplicadas.",
        len(result.valid_df),
        len(result.invalid_df),
        len(result.duplicates_df),
    )
    for aviso in result.stats.get("avisos", []):
        logger.warning("Aviso: %s", aviso)
    for out_file in written:
        logger.info("Arquivo salvo: %s", out_file)

    if args.abrir and written:
        open_path_cross_platform(written[0].parent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
