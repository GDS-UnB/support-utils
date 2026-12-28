"""CLI unificada para o Hub Grafico e utilitarios do support-utils."""

from __future__ import annotations

import argparse
import multiprocessing
import sys
from collections.abc import Sequence
from pathlib import Path

from support_utils.core.io import TabularReaderFactory
from support_utils.core.os_utils import configure_logging
from support_utils.workflows.disciplina_gds import ClosingOptions, DisciplinaClosingFacade, parse_decimal

SUBCOMMANDS: frozenset[str] = frozenset({"hub", "pdf", "unificar", "reconciliar", "gds"})


def _build_gds_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="support-utils gds",
        description="Aplica escala UnB, mencoes e arredondamento condicional (GDS).",
    )
    parser.add_argument("--input", dest="input_path", required=True, help="Planilha de notas (CSV/XLSX).")
    parser.add_argument("--output", dest="output_path", default="", help="Arquivo Excel final de saida.")
    parser.add_argument("--grade-col", default="NotaFinal", help="Nome da coluna de nota.")
    parser.add_argument("--freq-col", default="Frequencia", help="Nome da coluna de frequencia.")
    parser.add_argument("--mention-col", default="Mencao", help="Nome da coluna de mencao.")
    parser.add_argument("--id-col", default="matricula", help="Nome da coluna de matricula.")
    parser.add_argument("--name-col", default="nome", help="Nome da coluna de nome.")
    parser.add_argument(
        "--scale-mode",
        choices=["manter_0_10", "converter_0_100_para_0_10"],
        default="manter_0_10",
        help="Conversao de escala das notas.",
    )
    parser.add_argument("--tolerance", default="0.1", help="Tolerancia de arredondamento (padrao: 0.1).")
    parser.add_argument("--min-frequency", default="75.0", help="Frequencia minima em %% (padrao: 75.0).")
    parser.add_argument(
        "--preview-only",
        action="store_true",
        help="Exibe resumo dos candidatos sem gerar arquivo final.",
    )
    return parser


def _run_gds_cli(argv: list[str]) -> int:
    configure_logging()
    args = _build_gds_parser().parse_args(argv)
    in_path = Path(args.input_path).resolve()
    reader = TabularReaderFactory.create_default()
    try:
        df = reader.read(in_path)
        options = ClosingOptions(
            grade_column=args.grade_col,
            frequency_column=args.freq_col,
            mention_column=args.mention_col,
            id_column=args.id_col,
            name_column=args.name_col,
            scale_mode=args.scale_mode,
            rounding_tolerance=parse_decimal(args.tolerance),
            min_frequency=parse_decimal(args.min_frequency),
        )
        facade = DisciplinaClosingFacade()
        preview = facade.preview_closing(df, options)
        print(
            f"Previa GDS: {len(preview.evaluations)} registro(s) | "
            f"{len(preview.rounding_candidates)} elegivel(is) para arredondamento."
        )
        if args.preview_only:
            return 0
        out_path = (
            Path(args.output_path).resolve()
            if args.output_path
            else in_path.with_name(f"{in_path.stem}_FINAL_FECHAMENTO.xlsx")
        )
        result = facade.apply_closing(df, options)
        saved = facade.export_closing(result, out_path)
        print(f"Planilha final salva em: {saved}")
        return 0
    except Exception as exc:
        print(f"ERRO [gds]: {exc}", file=sys.stderr)
        return 1


def _run_hub(argv: list[str]) -> int:
    from support_utils.hub.app import main as hub_main

    return hub_main(argv)


def _print_help() -> None:
    print(
        "Uso: support-utils <comando> [opcoes]\n\n"
        "Comandos disponiveis:\n"
        "  hub          Abre o Hub Grafico Unificado (padrao sem argumentos)\n"
        "  pdf          Converte tabelas de PDFs em CSV/XLSX\n"
        "  unificar     Unifica (UNION) e valida planilhas CSV/XLSX\n"
        "  reconciliar  Reconcilia bases ou aplica aprovacoes de revisao\n"
        "  gds          Fechamento de notas e arredondamento (GDS/UnB)\n\n"
        "Use 'support-utils <comando> --help' para ver as opcoes de cada comando."
    )


def main(argv: Sequence[str] | None = None) -> int:
    multiprocessing.freeze_support()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        return _run_hub([])

    first = args[0]
    if first in ("-h", "--help"):
        _print_help()
        return 0

    if first == "--aba":
        return _run_hub(args)

    if first not in SUBCOMMANDS:
        print(
            f"Comando desconhecido: '{first}'. Use --help para ver os comandos disponiveis.", file=sys.stderr
        )
        return 2

    rest = args[1:]
    if first == "hub":
        return _run_hub(rest)
    if first == "pdf":
        from support_utils.pdf_converter.facade import main as pdf_main

        return pdf_main(rest)
    if first == "unificar":
        from support_utils.unifier.facade import main as unifier_main

        return unifier_main(rest)
    if first == "reconciliar":
        from support_utils.reconciler.facade import main as reconciler_main

        return reconciler_main(rest)
    return _run_gds_cli(rest)


if __name__ == "__main__":
    sys.exit(main())
