"""Entry point CLI e Fachada (Facade) para conversao de PDFs em CSV/XLSX."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any

from support_utils.core.config import load_json_config, resolve_path
from support_utils.core.os_utils import configure_logging, open_path_cross_platform
from support_utils.pdf_converter import (
    BatchConversionResult,
    ConversionOptions,
    PdfConversionEngine,
)

logger = logging.getLogger(__name__)


class ConverterFacade:
    """Fachada de alto nivel para conversao individual ou em lote de PDFs."""

    def __init__(self, engine: PdfConversionEngine | None = None) -> None:
        self._engine = engine or PdfConversionEngine()

    def run(
        self,
        input_path: Path,
        output_dir: Path | None = None,
        options: ConversionOptions | None = None,
    ) -> BatchConversionResult:
        return self._engine.convert_path(input_path, output_dir=output_dir, options=options)


def _options_from_config(cfg: dict[str, Any], args: argparse.Namespace) -> ConversionOptions:
    opt = cfg.get("opcoes", {})
    return ConversionOptions(
        extractor_name=args.extrator or str(opt.get("extrator", "pdfplumber")),
        strategy=args.estrategia or str(opt.get("estrategia", "default")),  # type: ignore[arg-type]
        output_format=args.formato or str(opt.get("formato_saida", "csv")),  # type: ignore[arg-type]
        deduplicate_headers=bool(opt.get("deduplicar_cabecalhos", True)),
        normalize_whitespace=bool(opt.get("limpar_espacos_quebras", True)),
        normalize_column_count=bool(opt.get("normalizar_colunas", True)),
        include_page_column=bool(args.incluir_pagina or opt.get("incluir_coluna_pagina", False)),
    )


def _log_batch_results(result: BatchConversionResult) -> None:
    for item in result.files:
        if not item.success:
            logger.error("FALHA: %s", item.error)
            continue
        logger.info(
            "OK: '%s' -> %d linha(s) de dados (%d pagina(s)). Saidas: %s",
            item.pdf_path.name,
            item.total_rows,
            item.total_pages,
            ", ".join(str(p) for p in item.output_files),
        )
        for warn in item.warnings:
            logger.warning("  Aviso: %s", warn)


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    parser = argparse.ArgumentParser(description="Converte tabelas de PDFs em planilhas CSV/XLSX.")
    parser.add_argument("--input", dest="input_path", type=str, default="", help="Arquivo PDF ou pasta.")
    parser.add_argument("--output-dir", type=str, default="", help="Pasta de saida (opcional).")
    parser.add_argument(
        "--formato",
        type=str,
        choices=["csv", "xlsx", "ambos"],
        default="",
        help="Formato de saida (csv, xlsx ou ambos).",
    )
    parser.add_argument("--extrator", type=str, default="", help="Extrator registrado (padrao: pdfplumber).")
    parser.add_argument(
        "--estrategia",
        type=str,
        choices=["default", "lattice", "stream"],
        default="",
        help="Estrategia de deteccao de tabelas.",
    )
    parser.add_argument("--incluir-pagina", action="store_true", help="Adiciona coluna PAGINA na saida.")
    parser.add_argument("--config", type=str, default="", help="Caminho para JSON de configuracao.")
    parser.add_argument("--abrir", action="store_true", help="Abre a pasta de saida ao concluir.")
    args = parser.parse_args(argv)

    cfg: dict[str, Any] = {}
    repo_root = Path(__file__).resolve().parents[3]
    base_dirs = [Path.cwd(), repo_root]
    if args.config:
        cfg_path = Path(args.config).resolve()
        try:
            cfg = load_json_config(cfg_path)
            base_dirs = [cfg_path.parent, repo_root, Path.cwd()]
        except Exception as exc:
            logger.error("Erro ao carregar configuracao: %s", exc)
            return 1

    arq = cfg.get("arquivos", {})
    raw_input = args.input_path or str(arq.get("entrada", ""))
    if not raw_input.strip():
        logger.error("Informe um arquivo PDF ou pasta usando --input ou 'arquivos.entrada' no JSON.")
        return 1

    input_path = resolve_path(raw_input, base_dirs)
    raw_out = args.output_dir or str(arq.get("pasta_saida", ""))
    output_dir = resolve_path(raw_out, base_dirs) if raw_out.strip() else None

    result = ConverterFacade().run(input_path, output_dir=output_dir, options=_options_from_config(cfg, args))
    _log_batch_results(result)

    if args.abrir and result.succeeded > 0:
        first_ok = next(item for item in result.files if item.success and item.output_files)
        open_path_cross_platform(first_ok.output_files[0].parent)

    return 0 if result.failed == 0 and result.succeeded > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
