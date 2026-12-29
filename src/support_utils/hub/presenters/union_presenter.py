"""Presenter MVP para o fluxo de UNION posicional (estilo PowerBI) no unificador."""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import pandas as pd

from support_utils.core.io import TabularReaderFactory
from support_utils.unifier import (
    ColumnAligner,
    OutputFormat,
    PositionalUnionPlan,
    UnificationEngine,
    UnificationOptions,
    UnificationResult,
    ValidationRuleSpec,
    apply_positional_union,
    build_unique_file_labels,
    export_unification_result,
    get_preset_labels,
    suggest_positional_union,
)


@dataclass
class LoadedTableInfo:
    """Metadados lidos de cada planilha selecionada pelo usuario."""

    path: Path
    headers: list[str]
    row_count: int
    df_sample: pd.DataFrame
    error: str = ""
    label: str = ""


def parse_order_input(raw: str, total_positions: int) -> int | None:
    """Converte texto digitado na coluna Ordem (ex: '2' ou '#2') em indice 0-based."""
    if total_positions <= 0:
        return None
    cleaned = str(raw or "").strip().lstrip("#").strip()
    if not cleaned.isdigit():
        return None
    value = int(cleaned)
    if 1 <= value <= total_positions:
        return value - 1
    return None


@dataclass
class UnionState:
    """Estado editavel do alinhamento posicional de colunas."""

    tables: list[LoadedTableInfo] = field(default_factory=list)
    final_columns: list[str] = field(default_factory=list)
    file_bindings: dict[str, list[str | None]] = field(default_factory=dict)


class UnionPresenter:
    """Gerencia leitura de multiplas tabelas, alinhamento posicional, previa e execucao."""

    MAX_HISTORY = 30

    def __init__(
        self,
        reader_factory: TabularReaderFactory | None = None,
        engine: UnificationEngine | None = None,
    ) -> None:
        self._reader_factory = reader_factory or TabularReaderFactory.create_default()
        self._engine = engine or UnificationEngine(reader_factory=self._reader_factory)
        self.state = UnionState()
        self._history: list[tuple[list[str], dict[str, list[str | None]]]] = []

    @property
    def can_undo(self) -> bool:
        return bool(self._history)

    def _push_history(self) -> None:
        snapshot = (
            list(self.state.final_columns),
            {k: list(v) for k, v in self.state.file_bindings.items()},
        )
        self._history.append(snapshot)
        if len(self._history) > self.MAX_HISTORY:
            self._history.pop(0)

    def undo(self) -> bool:
        """Restaura a ultima alteracao de colunas (Nielsen #3 — Controle e liberdade)."""
        if not self._history:
            return False
        cols, bindings = self._history.pop()
        self.state.final_columns = cols
        self.state.file_bindings = bindings
        return True

    @staticmethod
    def available_presets() -> dict[str, str]:
        return get_preset_labels()

    def _load_single_table(self, path: Path, label: str) -> LoadedTableInfo:
        try:
            df = self._reader_factory.read(path)
            return LoadedTableInfo(
                path=path,
                headers=[str(c) for c in df.columns],
                row_count=len(df),
                df_sample=df.head(50),
                label=label,
            )
        except Exception as exc:
            return LoadedTableInfo(
                path=path,
                headers=[],
                row_count=0,
                df_sample=pd.DataFrame(),
                error=str(exc),
                label=label,
            )

    def _relabel_tables(self) -> None:
        labels = build_unique_file_labels([t.path for t in self.state.tables])
        for tbl in self.state.tables:
            tbl.label = labels[tbl.path]

    def load_files(self, paths: Sequence[Path]) -> list[LoadedTableInfo]:
        resolved = [Path(p) for p in paths]
        labels = build_unique_file_labels(resolved)
        loaded = [self._load_single_table(p, labels[p]) for p in resolved]
        self.state.tables = loaded
        self._history.clear()
        self.auto_align()
        return loaded

    def add_files(self, paths: Sequence[Path]) -> list[LoadedTableInfo]:
        """Adiciona novos arquivos sem duplicar caminhos já carregados."""
        existing = {t.path.resolve() for t in self.state.tables}
        added: list[LoadedTableInfo] = []
        for raw_p in paths:
            p = Path(raw_p)
            if p.resolve() in existing:
                continue
            existing.add(p.resolve())
            info = self._load_single_table(p, p.name)
            self.state.tables.append(info)
            added.append(info)
        if added:
            self._relabel_tables()
            self.auto_align()
        return added

    def remove_file(self, label: str) -> bool:
        """Remove uma planilha carregada pelo seu rótulo único e realinha o plano."""
        before = len(self.state.tables)
        self.state.tables = [t for t in self.state.tables if (t.label or t.path.name) != label]
        if len(self.state.tables) == before:
            return False
        self._relabel_tables()
        self.auto_align()
        return True

    def clear_files(self) -> None:
        """Limpa todas as planilhas carregadas e o histórico de alinhamento."""
        self.state.tables.clear()
        self.state.final_columns.clear()
        self.state.file_bindings.clear()
        self._history.clear()

    def auto_align(self, aligner: ColumnAligner | None = None) -> PositionalUnionPlan:
        if self.state.final_columns:
            self._push_history()
        ok_tables = [t for t in self.state.tables if not t.error]
        headers_map = {(t.label or t.path.name): t.headers for t in ok_tables}
        samples_map = {(t.label or t.path.name): t.df_sample for t in ok_tables}
        plan = suggest_positional_union(headers_map, samples_by_file=samples_map, aligner=aligner)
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
        self._push_history()
        idx = len(self.state.final_columns) + 1
        self.state.final_columns.append(final_name or f"COLUNA_{idx}")
        for fname in self.state.file_bindings:
            self.state.file_bindings[fname].append(None)

    def remove_column_position(self, position: int) -> None:
        if not (0 <= position < len(self.state.final_columns)):
            return
        self._push_history()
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

    def reorder_column_position(self, from_pos: int, to_pos: int) -> bool:
        """Move uma coluna de from_pos diretamente para to_pos mantendo todos os arquivos alinhados."""
        total = len(self.state.final_columns)
        if not (0 <= from_pos < total and 0 <= to_pos < total) or from_pos == to_pos:
            return False
        self._push_history()
        moved_name = self.state.final_columns.pop(from_pos)
        self.state.final_columns.insert(to_pos, moved_name)
        for fname, row in self.state.file_bindings.items():
            if len(row) == total:
                moved_val = row.pop(from_pos)
                row.insert(to_pos, moved_val)
            else:
                self.state.file_bindings[fname] = row
        return True

    def move_column_position(self, position: int, direction: int) -> None:
        self.reorder_column_position(position, position + direction)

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
        samples = {(t.label or t.path.name): t.df_sample.head(5) for t in self.state.tables if not t.error}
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
        dedup_mode: Literal["nenhuma", "manter_primeiro", "manter_ultimo"] = (
            "manter_primeiro" if (remove_duplicates and dedup_column) else "nenhuma"
        )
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
