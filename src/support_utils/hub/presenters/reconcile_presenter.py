"""Presenter MVP para o modulo de reconciliacao multi-sinal."""

from __future__ import annotations

import copy
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from support_utils.reconciler import (
    DEFAULT_CONFIG,
    ExporterFactory,
    ReconciliationEngine,
    ReconciliationResult,
    TabularReaderFactory,
)
from support_utils.workflows.disciplina_gds import get_gds_sr_reconciliation_preset


class ReconcilePresenter:
    """Valida e executa a reconciliacao multi-sinal para uso na GUI."""

    def __init__(self, engine: ReconciliationEngine | None = None) -> None:
        self._reader = TabularReaderFactory.create_default()
        self._engine = engine or ReconciliationEngine()
        self._exporter = ExporterFactory.create_default()

    def validate_inputs(self, principal_path: str, candidate_path: str, output_dir: str) -> str | None:
        if not principal_path.strip():
            return "Selecione a Base Principal (planilha que voce deseja conciliar)."
        if not candidate_path.strip():
            return "Selecione a Base Candidata (onde os dados serao buscados)."
        if not Path(principal_path).exists():
            return "A Base Principal selecionada nao existe."
        if not Path(candidate_path).exists():
            return "A Base Candidata selecionada nao existe."
        if not output_dir.strip():
            return "Escolha a pasta onde o relatorio sera salvo."
        return None

    def _read_table_step(
        self,
        path_str: str,
        label: str,
        on_progress: Callable[[int, int, str], None] | None,
        cancel_event: threading.Event | None,
    ) -> Any:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Reconciliacao cancelada pelo usuario.")
        if on_progress is not None:
            on_progress(0, 1, f"Lendo {label}...")
        df = self._reader.read(Path(path_str))
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Reconciliacao cancelada pelo usuario.")
        return df

    def run(
        self,
        principal_path: str,
        candidate_path: str,
        reference_path: str,
        output_dir: str,
        report_name: str = "Reconciliacao_Bases.xlsx",
        filter_active: bool = False,
        use_gds_sr_preset: bool = False,
        on_progress: Callable[[int, int, str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> tuple[ReconciliationResult, Path]:
        err = self.validate_inputs(principal_path, candidate_path, output_dir)
        if err is not None:
            raise ValueError(err)

        cfg: dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        if use_gds_sr_preset:
            preset = get_gds_sr_reconciliation_preset()
            cfg["contexto"].update(preset["contexto"])
            cfg["colunas"].update(preset["colunas"])
            cfg["opcoes"].update(preset["opcoes"])
        else:
            cfg["colunas"]["principal_extras"] = ["*"]
            cfg["colunas"]["candidata_extras"] = ["*"]
            cfg["opcoes"]["filtrar_candidatos_ativos"] = filter_active
            cfg["opcoes"]["buscar_em_inativos_quando_sem_match"] = filter_active

        df_p = self._read_table_step(principal_path, "Base Principal", on_progress, cancel_event)
        df_c = self._read_table_step(candidate_path, "Base Candidata", on_progress, cancel_event)
        df_r = (
            self._read_table_step(reference_path, "Lista Oficial anti-colisao", on_progress, cancel_event)
            if reference_path.strip()
            else None
        )

        result = self._engine.reconcile(
            df_p,
            df_c,
            df_r,
            cfg,
            on_progress=on_progress,
            cancel_event=cancel_event,
        )
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Reconciliacao cancelada pelo usuario.")
        fname = report_name.strip() or "Reconciliacao_Bases.xlsx"
        if "." not in Path(fname).name:
            fname += ".xlsx"
        if on_progress is not None:
            on_progress(1, 1, f"Gerando relatorio Excel '{fname}'...")
        saved = self._exporter.export(result, Path(output_dir) / fname)
        return result, saved
