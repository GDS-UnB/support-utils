"""Presenter MVP para o fluxo de UNION posicional (estilo PowerBI) no unificarBDs."""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_UNI_DIR = _REPO_ROOT / "unificarBDs"
for _p in (_REPO_ROOT, _UNI_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from unificador import (  # noqa: E402
    OutputFormat,
    PositionalUnionPlan,
    UnificationEngine,
    UnificationOptions,
    UnificationResult,
    ValidationRuleSpec,
    apply_positional_union,
    export_unification_result,
    get_preset_labels,
    suggest_positional_union,
)

from support_core.io import TabularReaderFactory  # noqa: E402


@dataclass
class LoadedTableInfo:
    """Metadados lidos de cada planilha selecionada pelo usuario."""

    path: Path
    headers: list[str]
    row_count: int
    df_sample: pd.DataFrame
    error: str = ""


@dataclass
class UnionState:
    """Estado editavel do alinhamento posicional de colunas."""

    tables: list[LoadedTableInfo] = field(default_factory=list)
    final_columns: list[str] = field(default_factory=list)
    file_bindings: dict[str, list[str | None]] = field(default_factory=dict)


class UnionPresenter:
    """Gerencia leitura de multiplas tabelas, alinhamento posicional, previa e execucao."""

    def __init__(
        self,
        reader_factory: TabularReaderFactory | None = None,
        engine: UnificationEngine | None = None,
    ) -> None:
        self._reader_factory = reader_factory or TabularReaderFactory.create_default()
        self._engine = engine or UnificationEngine(reader_factory=self._reader_factory)
        self.state = UnionState()

    @staticmethod
    def available_presets() -> dict[str, str]:
        return get_preset_labels()

    def load_files(self, paths: Sequence[Path]) -> list[LoadedTableInfo]:
        loaded: list[LoadedTableInfo] = []
        for p in paths:
            path = Path(p)
            try:
                df = self._reader_factory.read(path)
                loaded.append(
                    LoadedTableInfo(
                        path=path,
                        headers=[str(c) for c in df.columns],
                        row_count=len(df),
                        df_sample=df.head(5),
                    )
                )
            except Exception as exc:
                loaded.append(
                    LoadedTableInfo(
                        path=path,
                        headers=[],
                        row_count=0,
                        df_sample=pd.DataFrame(),
                        error=str(exc),
                    )
                )
        self.state.tables = loaded
        self.auto_align()
        return loaded

    def auto_align(self) -> PositionalUnionPlan:
        ok_tables = [t for t in self.state.tables if not t.error]
        headers_map = {t.path.name: t.headers for t in ok_tables}
        plan = suggest_positional_union(headers_map)
        self.state.final_columns = list(plan.final_columns)
        self.state.file_bindings = {k: list(v) for k, v in plan.file_bindings.items()}
        return plan

    def all_existing_headers(self) -> list[str]:
        """Retorna lista unica de todos os cabecalhos encontrados (para ComboBox editavel)."""
        seen: list[str] = []
        for tbl in self.state.tables:
            for col in tbl.headers:
                if col not in seen:
                    seen.append(col)
        return seen

    def add_column_position(self, final_name: str = "") -> None:
        idx = len(self.state.final_columns) + 1
        self.state.final_columns.append(final_name or f"COLUNA_{idx}")
        for fname in self.state.file_bindings:
            self.state.file_bindings[fname].append(None)

    def remove_column_position(self, position: int) -> None:
        if not (0 <= position < len(self.state.final_columns)):
            return
        self.state.final_columns.pop(position)
        for fname in self.state.file_bindings:
            if position < len(self.state.file_bindings[fname]):
                self.state.file_bindings[fname].pop(position)

    def set_final_column_name(self, position: int, new_name: str) -> None:
        if 0 <= position < len(self.state.final_columns):
            self.state.final_columns[position] = new_name

    def set_file_binding(self, filename: str, position: int, source_column: str | None) -> None:
        if filename in self.state.file_bindings and 0 <= position < len(self.state.final_columns):
            self.state.file_bindings[filename][position] = source_column or None

    def move_column_position(self, position: int, direction: int) -> None:
        target = position + direction
        if not (
            0 <= position < len(self.state.final_columns) and 0 <= target < len(self.state.final_columns)
        ):
            return
        self.state.final_columns[position], self.state.final_columns[target] = (
            self.state.final_columns[target],
            self.state.final_columns[position],
        )
        for fname in self.state.file_bindings:
            row = self.state.file_bindings[fname]
            row[position], row[target] = row[target], row[position]

    def build_plan(self) -> PositionalUnionPlan:
        plan = PositionalUnionPlan(
            final_columns=tuple(self.state.final_columns),
            file_bindings={k: tuple(v) for k, v in self.state.file_bindings.items()},
        )
        plan.validate()
        return plan

    def validate_before_run(self, output_dir: str) -> str | None:
        ok_tables = [t for t in self.state.tables if not t.error]
        if not ok_tables:
            return "Selecione pelo menos uma planilha valida (.csv ou .xlsx)."
        try:
            self.build_plan()
        except ValueError as exc:
            return str(exc)
        if not output_dir.strip():
            return "Escolha a pasta onde o arquivo unificado sera salvo."
        return None

    def build_preview(self, include_origin: bool = True) -> pd.DataFrame:
        plan = self.build_plan()
        samples = {t.path.name: t.df_sample for t in self.state.tables if not t.error}
        return apply_positional_union(samples, plan, include_origin=include_origin).head(15)

    def execute(
        self,
        output_dir: str,
        output_format: OutputFormat = "xlsx",
        include_origin: bool = True,
        validation_preset: str = "",
        validation_column: str = "",
        remove_duplicates: bool = False,
        dedup_column: str = "",
        on_progress: Callable[[int, int, str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> tuple[UnificationResult, tuple[Path, ...]]:
        err = self.validate_before_run(output_dir)
        if err is not None:
            raise ValueError(err)
        plan = self.build_plan()
        validations: tuple[ValidationRuleSpec, ...] = ()
        if validation_preset and validation_column:
            validations = (ValidationRuleSpec(column=validation_column, preset=validation_preset),)
        dedup_mode = "manter_primeiro" if (remove_duplicates and dedup_column) else "nenhuma"
        dedup_keys = (dedup_column,) if (remove_duplicates and dedup_column) else ()
        opts = UnificationOptions(
            include_origin=include_origin,
            output_format=output_format,
            read_error_policy="registrar_e_continuar",
            positional_plan=plan,
            validations=validations,
            deduplication_mode=dedup_mode,
            deduplication_keys=dedup_keys,
        )
        ok_paths = [t.path for t in self.state.tables if not t.error]
        result = self._engine.unify_files(
            ok_paths,
            options=opts,
            on_progress=on_progress,
            cancel_event=cancel_event,
        )
        written = export_unification_result(result, Path(output_dir), output_format=output_format)
        return result, written
