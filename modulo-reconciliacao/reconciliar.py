"""Entry point CLI e Fachada (Facade) genérica para reconciliação multi-sinal de bases."""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path
import sys
from typing import Any, Sequence

import pandas as pd

# Garante importação do pacote local mesmo quando chamado a partir da raiz do repositório
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from reconciliador import (  # noqa: E402
    COLUMN_ALIASES,
    DEFAULT_CONFIG,
    ExporterFactory,
    InteractiveConfigWizard,
    ReconciliationEngine,
    ReconciliationResult,
    TabularReaderFactory,
    classify_identifier_error,
    load_config,
    normalize_name,
    resolve_path,
    significant_tokens,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


class ReconciliationFacade:
    """Fachada de alto nível que coordena leitura, reconciliação e exportação (DIP)."""

    def __init__(
        self,
        reader_factory: TabularReaderFactory | None = None,
        engine: ReconciliationEngine | None = None,
        exporter_factory: ExporterFactory | None = None,
    ) -> None:
        self._reader_factory = reader_factory or TabularReaderFactory.create_default()
        self._engine = engine or ReconciliationEngine()
        self._exporter_factory = exporter_factory or ExporterFactory.create_default()

    def run_from_config(
        self,
        config: dict[str, Any],
        base_dirs: Sequence[Path],
        open_after: bool = False,
        ask_open: bool = False,
    ) -> Path:
        arq = config["arquivos"]
        if not arq.get("base_principal") or not arq.get("base_candidata"):
            raise ValueError(
                "Os campos 'base_principal' e 'base_candidata' precisam estar preenchidos na configuração."
            )

        principal_path = resolve_path(arq["base_principal"], base_dirs)
        candidata_path = resolve_path(arq["base_candidata"], base_dirs)

        ref_df: pd.DataFrame | None = None
        if arq.get("base_referencia_oficial", "").strip():
            ref_path = resolve_path(arq["base_referencia_oficial"], base_dirs)
            logger.info("Lendo base de referência oficial: %s", ref_path)
            ref_df = self._reader_factory.read(ref_path)
        else:
            logger.info("Base de referência oficial não configurada; seguindo sem índice anti-colisão externo.")

        logger.info("Lendo base principal: %s", principal_path)
        principal_df = self._reader_factory.read(principal_path)
        logger.info("Lendo base candidata: %s", candidata_path)
        candidata_df = self._reader_factory.read(candidata_path)

        pasta_saida_str = arq.get("pasta_saida", "").strip()
        if pasta_saida_str:
            out_dir = resolve_path(pasta_saida_str, base_dirs)
        else:
            out_dir = principal_path.parent / "reconciliacao_output"

        nome_relatorio = (
            arq.get("nome_relatorio", "Reconciliacao_Bases.xlsx").strip()
            or "Reconciliacao_Bases.xlsx"
        )
        if "." not in Path(nome_relatorio).name:
            nome_relatorio += ".xlsx"
        out_path = out_dir / nome_relatorio

        logger.info("Executando reconciliação multi-sinal...")
        result = self._engine.reconcile(principal_df, candidata_df, ref_df, config)
        saved = self._exporter_factory.export(result, out_path)
        stats = result.stats

        print("\n=== Reconciliação Concluída ===")
        print(
            f"Registros analisados ({stats['nome_base_principal']}): {stats['total_base_principal']} "
            f"(vazias ignoradas: {stats['linhas_vazias_ignoradas']})"
        )
        print(
            f"Confirmados (Alta Confiança) : {stats['confirmados_total']} "
            f"({stats['confirmados_id_recuperado']} divergência recuperada / "
            f"{stats['confirmados_id_correto']} identificador já correto)"
        )
        print(
            f"Revisão Manual               : {stats['revisao_manual_registros']} registro(s) "
            f"({stats['revisao_manual_linhas']} linhas)"
        )
        print(
            f"Sem correspondência          : {stats['sem_correspondencia_total']} "
            f"({stats['sem_correspondencia_em_inativos']} localizados em inativos)"
        )
        print(f"Relatório salvo em           : {saved}\n")

        should_open = open_after or bool(
            config.get("opcoes", {}).get("abrir_relatorio_ao_finalizar", False)
        )
        if not should_open and ask_open:
            resp = input("Deseja abrir o relatório Excel gerado agora? (S/N) [S]: ").strip().lower()
            should_open = resp in ("", "s", "sim")

        if should_open and hasattr(os, "startfile"):
            try:
                os.startfile(str(saved))
            except OSError as err:
                logger.warning("Não foi possível abrir o arquivo automaticamente: %s", err)

        return saved


def reconcile_datasets(
    df_principal: pd.DataFrame,
    df_candidata: pd.DataFrame,
    df_referencia: pd.DataFrame | None,
    config: dict[str, Any],
) -> dict[str, Any]:
    return (
        ReconciliationEngine()
        .reconcile(df_principal, df_candidata, df_referencia, config)
        .as_legacy_dict()
    )


def export_report(results: dict[str, Any] | ReconciliationResult, output_path: Path) -> Path:
    if isinstance(results, dict):
        res_obj = ReconciliationResult(
            confirmed=results["confirmed"],
            review=results["review"],
            unmatched=results["unmatched"],
            audit=results["audit"],
            stats=results["stats"],
            report_title=results.get("report_title", "Relatório de Reconciliação Multi-Sinal"),
        )
    else:
        res_obj = results
    return ExporterFactory.create_default().export(res_obj, output_path)


def run_from_config(
    config: dict[str, Any],
    base_dirs: Sequence[Path],
    open_after: bool = False,
    ask_open: bool = False,
) -> Path:
    return ReconciliationFacade().run_from_config(
        config=config,
        base_dirs=base_dirs,
        open_after=open_after,
        ask_open=ask_open,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Reconciliador multi-sinal genérico para cruzamento de bases de registros."
    )
    parser.add_argument(
        "--config",
        type=str,
        default="",
        help="Caminho do arquivo JSON de configuração (padrão: config_reconciliacao.json).",
    )
    parser.add_argument(
        "--interativo",
        action="store_true",
        help="Abre assistente guiado para escolher os arquivos por janela ou terminal.",
    )
    parser.add_argument(
        "--abrir",
        action="store_true",
        help="Abre o relatório Excel automaticamente ao finalizar (Windows).",
    )
    parser.add_argument(
        "--perguntar-abrir",
        action="store_true",
        help="Pergunta ao final se deseja abrir o relatório Excel gerado.",
    )
    args = parser.parse_args(argv)

    script_dir = Path(__file__).resolve().parent
    repo_root = script_dir.parent
    default_cfg_path = script_dir / "config_reconciliacao.json"

    cfg_path = Path(args.config).resolve() if args.config else default_cfg_path
    base_dirs = [cfg_path.parent, repo_root, Path.cwd()]

    try:
        if args.interativo or (not args.config and not default_cfg_path.exists()):
            base_cfg = load_config(cfg_path) if cfg_path.exists() else DEFAULT_CONFIG
            config = InteractiveConfigWizard.run(base_cfg, repo_root, default_cfg_path)
            base_dirs = [repo_root, script_dir, Path.cwd()]
        else:
            if not cfg_path.exists():
                raise FileNotFoundError(
                    f"Arquivo de configuração não encontrado: {cfg_path}. "
                    "Execute com --interativo para escolher os arquivos sem editar JSON."
                )
            config = load_config(cfg_path)

        ReconciliationFacade().run_from_config(
            config,
            base_dirs=base_dirs,
            open_after=args.abrir,
            ask_open=args.perguntar_abrir,
        )
        return 0
    except Exception as exc:
        logger.error("Falha na reconciliação: %s", exc)
        return 1


__all__ = [
    "COLUMN_ALIASES",
    "DEFAULT_CONFIG",
    "ReconciliationFacade",
    "classify_identifier_error",
    "export_report",
    "load_config",
    "main",
    "normalize_name",
    "reconcile_datasets",
    "resolve_path",
    "run_from_config",
    "significant_tokens",
]

if __name__ == "__main__":
    sys.exit(main())
